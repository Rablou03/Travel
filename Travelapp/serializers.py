import copy

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from .models import Voyage, Destination, Activite, ParticipantVoyage


def erreurs_django_vers_drf(e):
    """Convertit une ValidationError Django en ValidationError DRF."""
    if hasattr(e, "error_dict"):
        return serializers.ValidationError(e.message_dict)
    return serializers.ValidationError({"non_field_errors": e.messages})


class ValidationModeleMixin:
    """Réutilise la méthode clean() du modèle : les règles métier sont écrites
    une seule fois (modèle) et appliquées partout (DRF, GraphQL, admin)."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is not None:
            obj = copy.copy(self.instance)  # ne pas modifier l'instance avant save()
            for champ, valeur in attrs.items():
                setattr(obj, champ, valeur)
        else:
            obj = self.Meta.model(**attrs)
        try:
            obj.clean()
        except DjangoValidationError as e:
            raise erreurs_django_vers_drf(e)
        return attrs


class UtilisateurSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username"]


class ActiviteSerializer(ValidationModeleMixin, serializers.ModelSerializer):
    class Meta:
        model = Activite
        fields = ["id", "destination", "nom", "description", "categorie", "date", "cout"]
        read_only_fields = ["id"]

    def validate_cout(self, value):
        if value < 0:
            raise serializers.ValidationError("Le coût ne peut pas être négatif.")
        return value


class DestinationSerializer(ValidationModeleMixin, serializers.ModelSerializer):
    nb_activites = serializers.IntegerField(read_only=True)
    cout_activites = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Destination
        fields = ["id", "voyage", "ville", "pays", "date_arrivee", "date_depart",
                  "nb_activites", "cout_activites"]
        read_only_fields = ["id"]


class DestinationDetailSerializer(DestinationSerializer):
    activites = ActiviteSerializer(many=True, read_only=True)

    class Meta(DestinationSerializer.Meta):
        fields = DestinationSerializer.Meta.fields + ["activites"]


class VoyageSerializer(ValidationModeleMixin, serializers.ModelSerializer):
    proprietaire = UtilisateurSerializer(read_only=True)
    nb_destinations = serializers.IntegerField(read_only=True)
    cout_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Voyage
        fields = ["id", "titre", "description", "date_debut", "date_fin", "statut",
                  "proprietaire", "nb_destinations", "cout_total",
                  "date_creation", "date_modification"]
        read_only_fields = ["id", "proprietaire", "date_creation", "date_modification"]


class ParticipantVoyageSerializer(serializers.ModelSerializer):
    nom_utilisateur = serializers.CharField(source="utilisateur.username", read_only=True)

    class Meta:
        model = ParticipantVoyage
        fields = ["id", "voyage", "utilisateur", "nom_utilisateur", "role", "date_adhesion"]
        read_only_fields = ["id", "date_adhesion"]
        validators = []  # l'unicité est vérifiée ci-dessous avec un message en français

    def validate(self, attrs):
        voyage = attrs.get("voyage", getattr(self.instance, "voyage", None))
        utilisateur = attrs.get("utilisateur", getattr(self.instance, "utilisateur", None))

        if self.instance is not None:
            if "voyage" in attrs and attrs["voyage"] != self.instance.voyage:
                raise serializers.ValidationError({"voyage": "Le voyage ne peut pas être changé."})
            if "utilisateur" in attrs and attrs["utilisateur"] != self.instance.utilisateur:
                raise serializers.ValidationError(
                    {"utilisateur": "L'utilisateur ne peut pas être changé."}
                )

        if voyage and utilisateur:
            if voyage.proprietaire_id == utilisateur.id:
                raise serializers.ValidationError(
                    {"utilisateur": "Le propriétaire fait déjà partie du voyage."}
                )
            doublon = ParticipantVoyage.objects.filter(voyage=voyage, utilisateur=utilisateur)
            if self.instance is not None:
                doublon = doublon.exclude(pk=self.instance.pk)
            if doublon.exists():
                raise serializers.ValidationError(
                    {"utilisateur": "Cet utilisateur participe déjà à ce voyage."}
                )
        return attrs


class VoyageDetailSerializer(VoyageSerializer):
    """Détail d'un voyage : destinations, activités et participants imbriqués."""
    destinations = DestinationDetailSerializer(many=True, read_only=True)
    participations = ParticipantVoyageSerializer(many=True, read_only=True)

    class Meta(VoyageSerializer.Meta):
        fields = VoyageSerializer.Meta.fields + ["destinations", "participations"]


# ---------------------------------------------------------------------------
# Création d'un voyage complet en une seule requête (démonstration d'une transaction)
# ---------------------------------------------------------------------------

class ActiviteImbriqueeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Activite
        fields = ["nom", "description", "categorie", "date", "cout"]


class DestinationImbriqueeSerializer(serializers.ModelSerializer):
    activites = ActiviteImbriqueeSerializer(many=True, required=False)

    class Meta:
        model = Destination
        fields = ["ville", "pays", "date_arrivee", "date_depart", "activites"]


class VoyageCompletSerializer(serializers.ModelSerializer):
    """Crée un voyage, ses destinations et leurs activités de façon atomique :
    si un seul élément est invalide, rien n'est enregistré (rollback)."""

    destinations = DestinationImbriqueeSerializer(many=True)

    class Meta:
        model = Voyage
        fields = ["id", "titre", "description", "date_debut", "date_fin", "statut", "destinations"]
        read_only_fields = ["id"]

    def create(self, validated_data):
        destinations = validated_data.pop("destinations")
        try:
            with transaction.atomic():
                voyage = Voyage(**validated_data)
                voyage.full_clean()
                voyage.save()
                for d in destinations:
                    activites = d.pop("activites", [])
                    destination = Destination(voyage=voyage, **d)
                    destination.full_clean()
                    destination.save()
                    for a in activites:
                        activite = Activite(destination=destination, **a)
                        activite.full_clean()
                        activite.save()
        except DjangoValidationError as e:
            # L'exception sort du bloc atomic : tout ce qui a été écrit est annulé.
            raise erreurs_django_vers_drf(e)
        return voyage

    def to_representation(self, instance):
        return VoyageDetailSerializer(instance, context=self.context).data
