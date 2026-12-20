from django.http import JsonResponse
from django.middleware.csrf import CsrfViewMiddleware
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from graphene_django.views import GraphQLView
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


@method_decorator(csrf_exempt, name="dispatch")
class GraphQLJWTView(GraphQLView):
    """Vue GraphQL qui accepte le même jeton JWT que l'API REST
    (en-tête « Authorization: Bearer <jeton> »).

    - Avec un JWT : pas de cookie, donc pas de risque CSRF -> exemption.
    - Sans JWT : la session Django est utilisée (GraphiQL après connexion à /admin/)
      et la protection CSRF est appliquée normalement.
    """

    def dispatch(self, request, *args, **kwargs):
        try:
            resultat = JWTAuthentication().authenticate(request)
        except AuthenticationFailed as e:
            return JsonResponse(
                {"errors": [{"message": f"Jeton invalide : {e.detail}"}]}, status=401
            )

        if resultat is not None:
            request.user = resultat[0]
        else:
            refus = CsrfViewMiddleware(lambda r: None).process_view(request, None, (), {})
            if refus is not None:
                return refus

        return super().dispatch(request, *args, **kwargs)
