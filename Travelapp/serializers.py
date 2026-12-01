from rest_framework import serializers
from .models import Voyage, Destination, Activite,ParticipantVoyage
from django.contrib.auth.models import User

class VoyageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Voyage
        fields = ["id", "titre", "description", "date_debut", "date_fin",
                  "statut", "proprietaire"]
        read_only_fields = ["id", "proprietaire"]

    def validate(self, data):
        debut = data.get("date_debut")
        fin = data.get("date_fin")
        if debut and fin and fin < debut:
            raise serializers.ValidationError(
                {"date_fin": "La date de fin ne peut pas précéder la date de début."}
            )
        return data


class DestinationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Destination
        fields = ["id", "voyage", "ville", "pays", "date_arrivee", "date_depart"]
        read_only_fields = ["id"]

    def validate(self, data):
        arrivee = data.get("date_arrivee")
        depart = data.get("date_depart")
        voyage = data.get("voyage")

        if arrivee and depart and depart < arrivee:
            raise serializers.ValidationError(
                {"date_depart": "La date de départ ne peut pas précéder la date d'arrivée."}
            )

        if voyage and arrivee and arrivee < voyage.date_debut:
            raise serializers.ValidationError(
                {"date_arrivee": "L'arrivée doit être dans les dates du voyage."}
            )
        if voyage and depart and depart > voyage.date_fin:
            raise serializers.ValidationError(
                {"date_depart": "Le départ doit être dans les dates du voyage."}
            )
        return data


class ActiviteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Activite
        fields = ["id", "destination", "nom", "descriptn",
                  "categorie", "date", "cout"]
        read_only_fields = ["id"]

    def validate_cout(self, value):
        if value < 0:
            raise serializers.ValidationError("Le coût ne peut pas être négatif.")
        return value

    def validate(self, data):
        destination = data.get("destination")
        date = data.get("date")
        if destination and date:
            if date < destination.date_arrivee or date > destination.date_depart:
                raise serializers.ValidationError(
                    {"date": "La date doit être dans les dates de la destination."}
                )
        return data

class ParticipantVoyageSerializer(serializers.ModelSerializer):
    nom_utilisateur = serializers.CharField(source="utilisateur.username", read_only=True)

    class Meta:
        model = ParticipantVoyage
        fields = ["id", "voyage", "utilisateur", "nom_utilisateur", "role", "date_adhesion"]
        read_only_fields = ["id", "voyage", "date_adhesion"]

    def validate_utilisateur(self, value):
        voyage = self.context.get("voyage")
        if voyage and voyage.proprietaire == value:
            raise serializers.ValidationError("Le propriétaire est déjà dans le voyage.")
        return value