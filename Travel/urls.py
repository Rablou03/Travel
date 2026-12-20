"""Routes principales de TravelHub.

- /admin/                 interface d'administration Django
- /api/auth/              inscription, connexion JWT, rafraîchissement du jeton
- /api/                   API REST (voyages, destinations, activités, participants)
- /api/externe/           accès direct aux services externes (Open-Meteo, Countries)
- /graphql/               API GraphQL + interface GraphiQL
- /swagger/, /redoc/      documentation interactive OpenAPI
"""
from django.contrib import admin
from django.urls import include, path
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework import permissions

from .graphql_view import GraphQLJWTView
from .schema import schema

schema_view = get_schema_view(
    openapi.Info(
        title="TravelHub API",
        default_version="v1",
        description="API REST de planification et de gestion de voyages (INF37407 — TP1).\n\n"
                    "Pour tester : POST /api/auth/login/ puis bouton **Authorize** avec "
                    "`Bearer <access>`.",
    ),
    public=True,
    permission_classes=[permissions.AllowAny],
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("Accounts.urls")),
    path("api/externe/", include("Extern.urls")),
    path("api/", include("Travelapp.urls")),
    path("graphql/", GraphQLJWTView.as_view(graphiql=True, schema=schema), name="graphql"),
    path("swagger.json", schema_view.without_ui(cache_timeout=0), name="schema-json"),
    path("swagger/", schema_view.with_ui("swagger", cache_timeout=0), name="schema-swagger-ui"),
    path("redoc/", schema_view.with_ui("redoc", cache_timeout=0), name="schema-redoc"),
]
