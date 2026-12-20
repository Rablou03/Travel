from django.urls import path
from . import views
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

urlpatterns = [
    path("authentification/", views.inscription, name="register"),
    path("login/", TokenObtainPairView.as_view(), name="login"), # revoie un token acces qui va expire
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("moi/", views.moi, name="moi"),
]