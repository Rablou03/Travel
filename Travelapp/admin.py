from django.contrib import admin
from .models import Voyage,Destination,Activite,ParticipantVoyage
# Register your madmin


@admin.register(Voyage)
class VoyageAdmin(admin.ModelAdmin):
    list_display = ("titre", "proprietaire", "date_debut", "date_fin", "statut")
    search_fields = ("titre", "description", "proprietaire__username")
    list_filter = ("statut", "date_debut")


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = ("ville", "pays", "voyage", "date_arrivee", "date_depart")
    search_fields = ("ville", "pays", "voyage__titre")
    list_filter = ("pays",)


@admin.register(Activite)
class ActiviteAdmin(admin.ModelAdmin):
    list_display = ("nom", "destination", "categorie", "date", "cout")
    search_fields = ("nom", "destination__ville")
    list_filter = ("categorie", "date")


@admin.register(ParticipantVoyage)
class ParticipantVoyageAdmin(admin.ModelAdmin):
    list_display = ("utilisateur", "voyage", "role", "date_adhesion")
    search_fields = ("utilisateur__username", "voyage__titre")
    list_filter = ("role",)