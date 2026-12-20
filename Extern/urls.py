from django.urls import path

from . import views

urlpatterns = [
    path("meteo/", views.meteo_ville, name="externe-meteo"),
    path("pays/<str:code>/", views.pays, name="externe-pays"),
]
