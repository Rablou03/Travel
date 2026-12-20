from decimal import Decimal

from django.db.models import Count, DecimalField, Sum, Value
from django.db.models.functions import Coalesce
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from Extern.services import agreger_destination

from .filters import ActiviteFilter, DestinationFilter, ParticipantVoyageFilter, VoyageFilter
from .models import Voyage, Destination, Activite, ParticipantVoyage
from .permissions import (
    PeutModifierSelonRole,
    peut_ajouter_contenu,
    role_de,
    voyages_accessibles,
    PROPRIETAIRE,
)
from .serializers import (
    ActiviteSerializer,
    DestinationDetailSerializer,
    DestinationSerializer,
    ParticipantVoyageSerializer,
    VoyageCompletSerializer,
    VoyageDetailSerializer,
    VoyageSerializer,
)

ZERO = Value(Decimal("0.00"), output_field=DecimalField(max_digits=12, decimal_places=2))


class VoyageViewSet(viewsets.ModelViewSet):
    """CRUD des voyages de l'utilisateur connecté (propriétaire ou participant).

    Filtres : statut, titre, pays, debut_apres, debut_avant, fin_apres, fin_avant,
    proprietaire_moi — Recherche : search — Tri : ordering (ex. -date_debut, cout_total).
    """
    permission_classes = [IsAuthenticated, PeutModifierSelonRole]
    filterset_class = VoyageFilter
    search_fields = ["titre", "description", "destinations__ville"]
    ordering_fields = ["titre", "date_debut", "date_fin", "statut", "date_creation",
                       "nb_destinations", "cout_total"]
    ordering = ["date_debut"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Voyage.objects.none()
        # Sous-requête sur les ids : évite que la jointure sur les participants
        # ne multiplie les lignes et fausse les agrégats (Count / Sum).
        ids = voyages_accessibles(self.request.user).values("pk")
        qs = (
            Voyage.objects.filter(pk__in=ids)
            .select_related("proprietaire")
            .annotate(
                nb_destinations=Count("destinations", distinct=True),
                cout_total=Coalesce(Sum("destinations__activites__cout"), ZERO),
            )
        )
        if self.action == "retrieve":
            qs = qs.prefetch_related(
                "destinations__activites", "participations__utilisateur"
            )
        return qs

    def get_serializer_class(self):
        if self.action == "retrieve":
            return VoyageDetailSerializer
        if self.action == "complet":
            return VoyageCompletSerializer
        return VoyageSerializer

    def perform_create(self, serializer):
        serializer.save(proprietaire=self.request.user)

    @swagger_auto_schema(
        request_body=VoyageCompletSerializer,
        responses={201: VoyageDetailSerializer},
        operation_description="Crée un voyage avec ses destinations et activités dans une "
                              "transaction : si un élément est invalide, rien n'est enregistré.",
    )
    @action(detail=False, methods=["post"])
    def complet(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(proprietaire=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def budget(self, request, pk=None):
        """Coût des activités du voyage, total et par catégorie (agrégation ORM)."""
        voyage = self.get_object()
        activites = Activite.objects.filter(destination__voyage=voyage)
        par_categorie = (
            activites.values("categorie")
            .annotate(total=Sum("cout"), nombre=Count("id"))
            .order_by("-total")
        )
        par_destination = (
            voyage.destinations.annotate(total=Coalesce(Sum("activites__cout"), ZERO))
            .values("id", "ville", "pays", "total")
        )
        return Response({
            "voyage": voyage.id,
            "total": activites.aggregate(total=Coalesce(Sum("cout"), ZERO))["total"],
            "par_categorie": list(par_categorie),
            "par_destination": list(par_destination),
        })


class DestinationViewSet(viewsets.ModelViewSet):
    """CRUD des destinations des voyages accessibles.

    Filtres : voyage, ville, pays, arrivee_apres, depart_avant — Tri : ordering.
    """
    permission_classes = [IsAuthenticated, PeutModifierSelonRole]
    filterset_class = DestinationFilter
    search_fields = ["ville", "pays"]
    ordering_fields = ["ville", "pays", "date_arrivee", "date_depart", "nb_activites",
                       "cout_activites"]
    ordering = ["date_arrivee"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Destination.objects.none()
        return (
            Destination.objects.filter(voyage__in=voyages_accessibles(self.request.user))
            .select_related("voyage", "voyage__proprietaire")
            .annotate(
                nb_activites=Count("activites"),
                cout_activites=Coalesce(Sum("activites__cout"), ZERO),
            )
        )

    def get_serializer_class(self):
        if self.action == "retrieve":
            return DestinationDetailSerializer
        return DestinationSerializer

    def _verifier_voyage(self, voyage):
        if not peut_ajouter_contenu(self.request.user, voyage):
            raise PermissionDenied("Vous ne pouvez pas ajouter une destination à ce voyage.")

    def perform_create(self, serializer):
        self._verifier_voyage(serializer.validated_data["voyage"])
        serializer.save()

    def perform_update(self, serializer):
        if "voyage" in serializer.validated_data:
            self._verifier_voyage(serializer.validated_data["voyage"])
        serializer.save()

    @action(detail=True, methods=["get"])
    def details(self, request, pk=None):
        """Agrégation : données PostgreSQL + Open-Meteo (REST) + Countries (GraphQL)."""
        destination = self.get_object()
        return Response(agreger_destination(destination))


class ActiviteViewSet(viewsets.ModelViewSet):
    """CRUD des activités.

    Filtres : destination, voyage, categorie, nom, cout_min, cout_max, date_apres,
    date_avant — Tri : ordering (ex. -cout).
    """
    serializer_class = ActiviteSerializer
    permission_classes = [IsAuthenticated, PeutModifierSelonRole]
    filterset_class = ActiviteFilter
    search_fields = ["nom", "description"]
    ordering_fields = ["nom", "date", "cout", "categorie"]
    ordering = ["date"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Activite.objects.none()
        return Activite.objects.filter(
            destination__voyage__in=voyages_accessibles(self.request.user)
        ).select_related("destination", "destination__voyage")

    def _verifier_destination(self, destination):
        if not peut_ajouter_contenu(self.request.user, destination.voyage):
            raise PermissionDenied("Vous ne pouvez pas ajouter une activité à ce voyage.")

    def perform_create(self, serializer):
        self._verifier_destination(serializer.validated_data["destination"])
        serializer.save()

    def perform_update(self, serializer):
        if "destination" in serializer.validated_data:
            self._verifier_destination(serializer.validated_data["destination"])
        serializer.save()


class ParticipantVoyageViewSet(viewsets.ModelViewSet):
    """Gestion des participants. Seul le propriétaire du voyage peut ajouter,
    modifier ou retirer des participants ; les membres peuvent les consulter."""
    serializer_class = ParticipantVoyageSerializer
    permission_classes = [IsAuthenticated, PeutModifierSelonRole]
    filterset_class = ParticipantVoyageFilter
    ordering_fields = ["date_adhesion", "role"]
    ordering = ["date_adhesion"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ParticipantVoyage.objects.none()
        return ParticipantVoyage.objects.filter(
            voyage__in=voyages_accessibles(self.request.user)
        ).select_related("utilisateur", "voyage")

    def perform_create(self, serializer):
        voyage = serializer.validated_data["voyage"]
        if role_de(self.request.user, voyage) != PROPRIETAIRE:
            raise PermissionDenied("Seul le propriétaire peut ajouter des participants.")
        serializer.save()
