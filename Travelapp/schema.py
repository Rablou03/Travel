"""API GraphQL de TravelHub (Graphene-Django).

Les mêmes règles d'accès que l'API REST sont appliquées (voir permissions.py) :
un utilisateur ne voit que les voyages dont il est propriétaire ou participant,
et ne peut modifier que selon son rôle.
"""
import json

import graphene
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Sum
from graphene.types.generic import GenericScalar
from graphene_django import DjangoObjectType
from graphql import GraphQLError

from Extern.services import agreger_destination

from .models import Activite, Destination, ParticipantVoyage, Voyage
from .permissions import (
    PROPRIETAIRE,
    peut_ajouter_contenu,
    peut_modifier,
    role_de,
    voyages_accessibles,
)

# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------

def utilisateur_connecte(info):
    user = info.context.user
    if not user.is_authenticated:
        raise GraphQLError("Authentification requise.")
    return user


def _accessibles(info, queryset, prefixe):
    user = info.context.user
    if not user.is_authenticated:
        return queryset.none()
    return queryset.filter(**{f"{prefixe}__in": voyages_accessibles(user)})


def obtenir(info, modele, pk):
    """Récupère un objet accessible à l'utilisateur, sinon « introuvable »
    (on ne révèle pas l'existence des ressources des autres)."""
    utilisateur_connecte(info)
    prefixe = {
        Voyage: "pk",
        Destination: "voyage",
        Activite: "destination__voyage",
        ParticipantVoyage: "voyage",
    }[modele]
    qs = _accessibles(info, modele.objects.all(), prefixe)
    try:
        return qs.get(pk=pk)
    except modele.DoesNotExist:
        raise GraphQLError(f"{modele._meta.verbose_name.capitalize()} {pk} introuvable.")


def exiger_modification(info, obj):
    if not peut_modifier(info.context.user, obj):
        raise GraphQLError("Vous n'avez pas les droits nécessaires sur ce voyage.")


def enregistrer(obj):
    """Valide (clean + contraintes) puis enregistre ; erreurs lisibles pour le client."""
    try:
        obj.full_clean()
    except ValidationError as e:
        if hasattr(e, "message_dict"):
            details = "; ".join(f"{champ} : {' '.join(msgs)}" for champ, msgs in e.message_dict.items())
        else:
            details = " ".join(e.messages)
        raise GraphQLError(f"Données invalides — {details}")
    obj.save()
    return obj


def appliquer(obj, valeurs):
    for champ, valeur in valeurs.items():
        if valeur is not None:
            setattr(obj, champ, valeur)


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

class UtilisateurType(DjangoObjectType):
    class Meta:
        model = User
        # Jamais le mot de passe, l'e-mail ou les indicateurs d'administration.
        fields = ("id", "username", "first_name", "last_name")


class ActiviteType(DjangoObjectType):
    class Meta:
        model = Activite
        fields = ("id", "destination", "nom", "description", "categorie", "date", "cout")
        convert_choices_to_enum = False

    @classmethod
    def get_queryset(cls, queryset, info):
        return _accessibles(info, queryset, "destination__voyage")


class DestinationType(DjangoObjectType):
    cout_activites = graphene.Decimal()

    class Meta:
        model = Destination
        fields = ("id", "voyage", "ville", "pays", "date_arrivee", "date_depart", "activites")

    @classmethod
    def get_queryset(cls, queryset, info):
        return _accessibles(info, queryset, "voyage")

    def resolve_cout_activites(self, info):
        return self.activites.aggregate(t=Sum("cout"))["t"] or 0


class ParticipantVoyageType(DjangoObjectType):
    class Meta:
        model = ParticipantVoyage
        fields = ("id", "voyage", "utilisateur", "role", "date_adhesion")
        convert_choices_to_enum = False

    @classmethod
    def get_queryset(cls, queryset, info):
        return _accessibles(info, queryset, "voyage")


class VoyageType(DjangoObjectType):
    cout_total = graphene.Decimal()
    mon_role = graphene.String()

    class Meta:
        model = Voyage
        fields = ("id", "titre", "description", "date_debut", "date_fin", "statut",
                  "proprietaire", "participants", "participations", "destinations",
                  "date_creation", "date_modification")
        convert_choices_to_enum = False

    @classmethod
    def get_queryset(cls, queryset, info):
        user = info.context.user
        if not user.is_authenticated:
            return queryset.none()
        return queryset.filter(pk__in=voyages_accessibles(user).values("pk"))

    def resolve_cout_total(self, info):
        return Activite.objects.filter(destination__voyage=self).aggregate(t=Sum("cout"))["t"] or 0

    def resolve_mon_role(self, info):
        return role_de(info.context.user, self)


# ---------------------------------------------------------------------------
# Requêtes
# ---------------------------------------------------------------------------

ORDRES_VOYAGE = {"titre", "-titre", "date_debut", "-date_debut", "date_fin", "-date_fin",
                 "statut", "-statut"}
ORDRES_ACTIVITE = {"date", "-date", "cout", "-cout", "nom", "-nom"}


class Query(graphene.ObjectType):
    moi = graphene.Field(UtilisateurType)

    voyages = graphene.List(
        graphene.NonNull(VoyageType),
        statut=graphene.String(),
        titre=graphene.String(description="Recherche partielle dans le titre"),
        pays=graphene.String(description="Voyages ayant une destination dans ce pays"),
        ordre=graphene.String(description="titre, date_debut, date_fin, statut (préfixe - pour décroissant)"),
    )
    voyage = graphene.Field(VoyageType, id=graphene.ID(required=True))

    destinations = graphene.List(
        graphene.NonNull(DestinationType),
        voyage_id=graphene.ID(),
        pays=graphene.String(),
    )
    destination = graphene.Field(DestinationType, id=graphene.ID(required=True))
    details_destination = graphene.Field(
        GenericScalar,
        id=graphene.ID(required=True),
        description="Agrégation PostgreSQL + Open-Meteo (REST) + Countries (GraphQL)",
    )

    activites = graphene.List(
        graphene.NonNull(ActiviteType),
        destination_id=graphene.ID(),
        categorie=graphene.String(),
        cout_max=graphene.Decimal(),
        ordre=graphene.String(description="date, cout, nom (préfixe - pour décroissant)"),
    )

    def resolve_moi(self, info):
        return utilisateur_connecte(info)

    def resolve_voyages(self, info, statut=None, titre=None, pays=None, ordre=None):
        user = utilisateur_connecte(info)
        qs = Voyage.objects.filter(pk__in=voyages_accessibles(user).values("pk")).select_related("proprietaire")
        if statut:
            qs = qs.filter(statut=statut)
        if titre:
            qs = qs.filter(titre__icontains=titre)
        if pays:
            qs = qs.filter(destinations__pays__icontains=pays).distinct()
        if ordre:
            if ordre not in ORDRES_VOYAGE:
                raise GraphQLError(f"Ordre invalide. Valeurs permises : {sorted(ORDRES_VOYAGE)}")
            qs = qs.order_by(ordre)
        return qs

    def resolve_voyage(self, info, id):
        return obtenir(info, Voyage, id)

    def resolve_destinations(self, info, voyage_id=None, pays=None):
        utilisateur_connecte(info)
        qs = _accessibles(info, Destination.objects.select_related("voyage"), "voyage")
        if voyage_id:
            qs = qs.filter(voyage_id=voyage_id)
        if pays:
            qs = qs.filter(pays__icontains=pays)
        return qs

    def resolve_destination(self, info, id):
        return obtenir(info, Destination, id)

    def resolve_details_destination(self, info, id):
        destination = obtenir(info, Destination, id)
        # dates / décimaux -> types JSON
        return json.loads(json.dumps(agreger_destination(destination), cls=DjangoJSONEncoder))

    def resolve_activites(self, info, destination_id=None, categorie=None, cout_max=None, ordre=None):
        utilisateur_connecte(info)
        qs = _accessibles(info, Activite.objects.all(), "destination__voyage")
        if destination_id:
            qs = qs.filter(destination_id=destination_id)
        if categorie:
            qs = qs.filter(categorie=categorie)
        if cout_max is not None:
            qs = qs.filter(cout__lte=cout_max)
        if ordre:
            if ordre not in ORDRES_ACTIVITE:
                raise GraphQLError(f"Ordre invalide. Valeurs permises : {sorted(ORDRES_ACTIVITE)}")
            qs = qs.order_by(ordre)
        return qs


# ---------------------------------------------------------------------------
# Mutations
# ---------------------------------------------------------------------------

class CreerVoyage(graphene.Mutation):
    class Arguments:
        titre = graphene.String(required=True)
        description = graphene.String()
        date_debut = graphene.Date(required=True)
        date_fin = graphene.Date(required=True)
        statut = graphene.String()

    voyage = graphene.Field(VoyageType)

    def mutate(self, info, **donnees):
        user = utilisateur_connecte(info)
        voyage = Voyage(proprietaire=user)
        appliquer(voyage, donnees)
        return CreerVoyage(voyage=enregistrer(voyage))


class ModifierVoyage(graphene.Mutation):
    class Arguments:
        id = graphene.ID(required=True)
        titre = graphene.String()
        description = graphene.String()
        date_debut = graphene.Date()
        date_fin = graphene.Date()
        statut = graphene.String()

    voyage = graphene.Field(VoyageType)

    def mutate(self, info, id, **donnees):
        voyage = obtenir(info, Voyage, id)
        exiger_modification(info, voyage)
        appliquer(voyage, donnees)
        return ModifierVoyage(voyage=enregistrer(voyage))


class SupprimerVoyage(graphene.Mutation):
    class Arguments:
        id = graphene.ID(required=True)

    ok = graphene.Boolean()

    def mutate(self, info, id):
        voyage = obtenir(info, Voyage, id)
        exiger_modification(info, voyage)
        voyage.delete()
        return SupprimerVoyage(ok=True)


class CreerDestination(graphene.Mutation):
    class Arguments:
        voyage_id = graphene.ID(required=True)
        ville = graphene.String(required=True)
        pays = graphene.String(required=True)
        date_arrivee = graphene.Date(required=True)
        date_depart = graphene.Date(required=True)

    destination = graphene.Field(DestinationType)

    def mutate(self, info, voyage_id, **donnees):
        voyage = obtenir(info, Voyage, voyage_id)
        if not peut_ajouter_contenu(info.context.user, voyage):
            raise GraphQLError("Vous ne pouvez pas ajouter une destination à ce voyage.")
        destination = Destination(voyage=voyage, **donnees)
        return CreerDestination(destination=enregistrer(destination))


class ModifierDestination(graphene.Mutation):
    class Arguments:
        id = graphene.ID(required=True)
        ville = graphene.String()
        pays = graphene.String()
        date_arrivee = graphene.Date()
        date_depart = graphene.Date()

    destination = graphene.Field(DestinationType)

    def mutate(self, info, id, **donnees):
        destination = obtenir(info, Destination, id)
        exiger_modification(info, destination)
        appliquer(destination, donnees)
        return ModifierDestination(destination=enregistrer(destination))


class SupprimerDestination(graphene.Mutation):
    class Arguments:
        id = graphene.ID(required=True)

    ok = graphene.Boolean()

    def mutate(self, info, id):
        destination = obtenir(info, Destination, id)
        exiger_modification(info, destination)
        destination.delete()
        return SupprimerDestination(ok=True)


class CreerActivite(graphene.Mutation):
    class Arguments:
        destination_id = graphene.ID(required=True)
        nom = graphene.String(required=True)
        description = graphene.String()
        categorie = graphene.String()
        date = graphene.Date(required=True)
        cout = graphene.Decimal()

    activite = graphene.Field(ActiviteType)

    def mutate(self, info, destination_id, **donnees):
        destination = obtenir(info, Destination, destination_id)
        if not peut_ajouter_contenu(info.context.user, destination.voyage):
            raise GraphQLError("Vous ne pouvez pas ajouter une activité à ce voyage.")
        activite = Activite(destination=destination)
        appliquer(activite, donnees)
        return CreerActivite(activite=enregistrer(activite))


class ModifierActivite(graphene.Mutation):
    class Arguments:
        id = graphene.ID(required=True)
        nom = graphene.String()
        description = graphene.String()
        categorie = graphene.String()
        date = graphene.Date()
        cout = graphene.Decimal()

    activite = graphene.Field(ActiviteType)

    def mutate(self, info, id, **donnees):
        activite = obtenir(info, Activite, id)
        exiger_modification(info, activite)
        appliquer(activite, donnees)
        return ModifierActivite(activite=enregistrer(activite))


class SupprimerActivite(graphene.Mutation):
    class Arguments:
        id = graphene.ID(required=True)

    ok = graphene.Boolean()

    def mutate(self, info, id):
        activite = obtenir(info, Activite, id)
        exiger_modification(info, activite)
        activite.delete()
        return SupprimerActivite(ok=True)


class AjouterParticipant(graphene.Mutation):
    class Arguments:
        voyage_id = graphene.ID(required=True)
        username = graphene.String(required=True)
        role = graphene.String(description="editeur ou lecteur (défaut)")

    participation = graphene.Field(ParticipantVoyageType)

    def mutate(self, info, voyage_id, username, role=None):
        voyage = obtenir(info, Voyage, voyage_id)
        if role_de(info.context.user, voyage) != PROPRIETAIRE:
            raise GraphQLError("Seul le propriétaire peut ajouter des participants.")
        try:
            utilisateur = User.objects.get(username=username)
        except User.DoesNotExist:
            raise GraphQLError(f"Utilisateur « {username} » introuvable.")
        participation = ParticipantVoyage(voyage=voyage, utilisateur=utilisateur)
        appliquer(participation, {"role": role})
        return AjouterParticipant(participation=enregistrer(participation))


class RetirerParticipant(graphene.Mutation):
    class Arguments:
        id = graphene.ID(required=True)

    ok = graphene.Boolean()

    def mutate(self, info, id):
        participation = obtenir(info, ParticipantVoyage, id)
        exiger_modification(info, participation)
        participation.delete()
        return RetirerParticipant(ok=True)


class Mutation(graphene.ObjectType):
    creer_voyage = CreerVoyage.Field()
    modifier_voyage = ModifierVoyage.Field()
    supprimer_voyage = SupprimerVoyage.Field()
    creer_destination = CreerDestination.Field()
    modifier_destination = ModifierDestination.Field()
    supprimer_destination = SupprimerDestination.Field()
    creer_activite = CreerActivite.Field()
    modifier_activite = ModifierActivite.Field()
    supprimer_activite = SupprimerActivite.Field()
    ajouter_participant = AjouterParticipant.Field()
    retirer_participant = RetirerParticipant.Field()
