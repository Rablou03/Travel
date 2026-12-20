"""Règles de contrôle d'accès partagées par l'API REST et l'API GraphQL.

Rôles sur un voyage :
- proprietaire : tous les droits (voyage, destinations, activités, participants) ;
- editeur      : lecture + création/modification/suppression des destinations et activités ;
- lecteur      : lecture seulement ;
- aucun rôle   : la ressource est invisible (404), pour éviter de révéler son existence.
"""
from django.db.models import Q
from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import ParticipantVoyage, Voyage, Destination, Activite

PROPRIETAIRE = "proprietaire"
EDITEUR = ParticipantVoyage.Role.EDITEUR
LECTEUR = ParticipantVoyage.Role.LECTEUR


def trouver_voyage(obj):
    """Remonte jusqu'au voyage, quel que soit l'objet."""
    if isinstance(obj, Voyage):
        return obj
    if isinstance(obj, Destination):
        return obj.voyage
    if isinstance(obj, Activite):
        return obj.destination.voyage
    return obj.voyage  # ParticipantVoyage


def role_de(user, voyage):
    if not user or not user.is_authenticated:
        return None
    if voyage.proprietaire_id == user.id:
        return PROPRIETAIRE
    lien = ParticipantVoyage.objects.filter(voyage=voyage, utilisateur=user).first()
    return lien.role if lien else None


def filtre_membre(user, prefixe=""):
    """Condition Q « l'utilisateur est propriétaire ou participant du voyage »."""
    return Q(**{f"{prefixe}proprietaire": user}) | Q(**{f"{prefixe}participants": user})


def voyages_accessibles(user):
    return Voyage.objects.filter(filtre_membre(user)).distinct()


def peut_lire(user, obj):
    return role_de(user, trouver_voyage(obj)) is not None


def peut_modifier(user, obj):
    """Droit d'écriture sur un objet existant (ou sur le voyage parent d'un nouvel objet)."""
    role = role_de(user, trouver_voyage(obj))
    if role == PROPRIETAIRE:
        return True
    return role == EDITEUR and isinstance(obj, (Destination, Activite))


def peut_ajouter_contenu(user, voyage):
    """Ajouter une destination ou une activité : propriétaire ou éditeur."""
    return role_de(user, voyage) in (PROPRIETAIRE, EDITEUR)


class PeutModifierSelonRole(BasePermission):
    """Lecture : tout membre. Écriture : propriétaire, ou éditeur
    (sauf sur le voyage lui-même et sur les participants)."""

    message = "Vous n'avez pas les droits nécessaires sur ce voyage."

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return peut_lire(request.user, obj)
        return peut_modifier(request.user, obj)
