"""Points d'accès qui exposent directement les services externes
(utile pour tester l'intégration séparément de l'agrégation)."""
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .countries import PaysIntrouvable, infos_pays
from .open_meteo import AucuneDonnee, DestinationIntrouvable, ServiceExterneError, geocoder, meteo


def _erreur(message, code):
    return Response({"detail": message}, status=code)


@swagger_auto_schema(
    method="get",
    manual_parameters=[
        openapi.Parameter("ville", openapi.IN_QUERY, type=openapi.TYPE_STRING, required=True),
        openapi.Parameter("pays", openapi.IN_QUERY, type=openapi.TYPE_STRING),
    ],
    operation_description="Géocodage + météo d'une ville (Open-Meteo, REST).",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def meteo_ville(request):
    ville = request.query_params.get("ville", "").strip()
    if not ville:
        return _erreur("Le paramètre « ville » est obligatoire.", status.HTTP_400_BAD_REQUEST)
    try:
        geo = geocoder(ville, request.query_params.get("pays"))
        return Response({"geolocalisation": geo, "meteo": meteo(geo["latitude"], geo["longitude"])})
    except DestinationIntrouvable as e:
        return _erreur(str(e), status.HTTP_404_NOT_FOUND)
    except AucuneDonnee as e:
        return _erreur(str(e), status.HTTP_404_NOT_FOUND)
    except ServiceExterneError as e:
        return _erreur(str(e), status.HTTP_503_SERVICE_UNAVAILABLE)


@swagger_auto_schema(method="get", operation_description="Informations d'un pays (Countries, GraphQL).")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def pays(request, code):
    try:
        return Response(infos_pays(code))
    except PaysIntrouvable as e:
        return _erreur(str(e), status.HTTP_404_NOT_FOUND)
    except ServiceExterneError as e:
        return _erreur(str(e), status.HTTP_503_SERVICE_UNAVAILABLE)
