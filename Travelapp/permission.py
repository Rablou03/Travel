from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import ParticipantVoyage, Voyage, Destination, Activite


def trouver_voyage(obj):
    """Remonte jusqu'au voyage, quel que soit l'objet."""
    if isinstance(obj, Voyage):
        return obj
    if isinstance(obj, Destination):
        return obj.voyage
    if isinstance(obj, Activite):
        return obj.destination.voyage
    return obj.voyage          # ParticipantVoyage


def role_de(user, voyage):
    if voyage.proprietaire == user:
        return "proprietaire"
    lien = ParticipantVoyage.objects.filter(voyage=voyage, utilisateur=user).first()
    return lien.role if lien else None


class PeutModifierSelonRole(BasePermission):
    """Lecture : tout membre. Écriture : propriétaire, ou éditeur
    (sauf sur le voyage lui-même et sur les participants)."""

    def has_object_permission(self, request, view, obj):
        voyage = trouver_voyage(obj)
        role = role_de(request.user, voyage)

        if role is None:
            return False
        if request.method in SAFE_METHODS:
            return True
        if role == "proprietaire":
            return True
        if role == "editeur" and isinstance(obj, (Destination, Activite)):
            return True
        return False