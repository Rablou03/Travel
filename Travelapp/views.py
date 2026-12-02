from django.shortcuts import render

# Create your views here.
from django.db.models import Q
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied

from .models import Voyage,Destination,Activite,ParticipantVoyage
from .serializers import VoyageSerializer,DestinationSerializer,ActiviteSerializer,ParticipantVoyageSerializer

from .permission import PeutModifierSelonRole

permission_classes = [IsAuthenticated, PeutModifierSelonRole]

class VoyageViewSet(viewsets.ModelViewSet):
    serializer_class = VoyageSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user= self.request.user
        return Voyage.objects.filter(
            Q(proprietaire=user) | Q(participants=user)
        ).distinct()
    
    def perform_create(self, serializer):
        serializer.save(proprietaire=self.request.user)

class DestinationViewSet(viewsets.ModelViewSet):
    serializer_class = DestinationSerializer
    permission_classes = [IsAuthenticated]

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
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return Activite.objects.filter(
            Q(voyage__proprietaire=user) | Q(voyage__participants=user)
        ).distinct()

    def perform_create(self, serializer):
        voyage = serializer.validated_data["voyage"]
        if voyage.proprietaire != self.request.user:
            raise PermissionDenied("Vous ne pouvez pas ajouter une activité à ce voyage.")
        serializer.save()

class ParticipantVoyageViewSet(viewsets.ModelViewSet):
    serializer_class = ParticipantVoyageSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return ParticipantVoyageSerializer.objects.filter(
            Q(voyage__proprietaire=user) | Q(voyage__participants=user)
        ).distinct()

    def perform_create(self, serializer):
        voyage = serializer.validated_data["voyage"]
        if voyage.proprietaire != self.request.user:
            raise PermissionDenied("Vous ne pouvez pas ajouter des participants à ce voyage.")
        serializer.save()

