from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .serializers import CompteSerializer, ProfilSerializer


@swagger_auto_schema(method="post", request_body=CompteSerializer, responses={201: CompteSerializer})
@api_view(["POST"])  # cette vue n'accepte que les POST
@permission_classes([AllowAny])  # ouverte : on s'inscrit avant d'avoir un jeton
@throttle_classes([AnonRateThrottle])
def inscription(request):
    serializer = CompteSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@swagger_auto_schema(method="get", responses={200: ProfilSerializer})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def moi(request):
    """Profil de l'utilisateur connecté et nombre de voyages."""
    return Response(ProfilSerializer(request.user).data)
