from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from .models import Voyage, Destination, Activite, ParticipantVoyage
from .permissions import PeutModifierSelonRole
from .serializers import (VoyageSerializer,DestinationSerializer,ActiviteSerializer,ParticipantVoyageSerializer)


class VoyageViewSet(viewsets.ModelViewSet):
    serializer_class = VoyageSerializer
    permission_classes = [IsAuthenticated, PeutModifierSelonRole]

    def get_queryset(self):
        user = self.request.user
        return Voyage.objects.filter(
            Q(proprietaire=user) | Q(participants=user)
        ).distinct()

    def perform_create(self, serializer):
        serializer.save(proprietaire=self.request.user)


class DestinationViewSet(viewsets.ModelViewSet):
    serializer_class = DestinationSerializer
    permission_classes = [IsAuthenticated, PeutModifierSelonRole]

    def get_queryset(self):
        user = self.request.user
        return Destination.objects.filter(
            Q(voyage__proprietaire=user) | Q(voyage__participants=user)
        ).distinct()

    def perform_create(self, serializer):
        voyage = serializer.validated_data["voyage"]
        if voyage.proprietaire != self.request.user:
            raise PermissionDenied("Vous ne pouvez pas ajouter une destination à ce voyage.")
        serializer.save()


class ActiviteViewSet(viewsets.ModelViewSet):
    serializer_class = ActiviteSerializer
    permission_classes = [IsAuthenticated, PeutModifierSelonRole]

    def get_queryset(self):
        user = self.request.user
        return Activite.objects.filter(
            Q(destination__voyage__proprietaire=user)
            | Q(destination__voyage__participants=user)
        ).distinct()

    def perform_create(self, serializer):
        destination = serializer.validated_data["destination"]
        if destination.voyage.proprietaire != self.request.user:
            raise PermissionDenied("Vous ne pouvez pas ajouter une activité à ce voyage.")
        serializer.save()


class ParticipantVoyageViewSet(viewsets.ModelViewSet):
    serializer_class = ParticipantVoyageSerializer
    permission_classes = [IsAuthenticated, PeutModifierSelonRole]

    def get_queryset(self):
        user = self.request.user
        return ParticipantVoyage.objects.filter(
            Q(voyage__proprietaire=user) | Q(voyage__participants=user)
        ).distinct()

    def perform_create(self, serializer):
        voyage = serializer.validated_data["voyage"]
        if voyage.proprietaire != self.request.user:
            raise PermissionDenied("Vous ne pouvez pas ajouter des participants à ce voyage.")
        serializer.save()