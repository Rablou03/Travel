from django.contrib import admin
from django.db.models import Count, Sum

from .models import Voyage, Destination, Activite, ParticipantVoyage


class DestinationInline(admin.TabularInline):
    model = Destination
    extra = 0
    show_change_link = True


class ParticipantInline(admin.TabularInline):
    model = ParticipantVoyage
    extra = 0
    autocomplete_fields = ("utilisateur",)
    readonly_fields = ("date_adhesion",)


class ActiviteInline(admin.TabularInline):
    model = Activite
    extra = 0


@admin.register(Voyage)
class VoyageAdmin(admin.ModelAdmin):
    list_display = ("titre", "proprietaire", "date_debut", "date_fin", "statut",
                    "nb_destinations", "nb_participants")
    list_select_related = ("proprietaire",)
    search_fields = ("titre", "description", "proprietaire__username", "destinations__ville")
    list_filter = ("statut", "date_debut", "proprietaire")
    list_editable = ("statut",)
    date_hierarchy = "date_debut"
    autocomplete_fields = ("proprietaire",)
    readonly_fields = ("date_creation", "date_modification")
    inlines = (DestinationInline, ParticipantInline)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _nb_destinations=Count("destinations", distinct=True),
            _nb_participants=Count("participations", distinct=True),
        )

    @admin.display(description="Destinations", ordering="_nb_destinations")
    def nb_destinations(self, obj):
        return obj._nb_destinations

    @admin.display(description="Participants", ordering="_nb_participants")
    def nb_participants(self, obj):
        return obj._nb_participants


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = ("ville", "pays", "voyage", "date_arrivee", "date_depart", "cout_activites")
    list_select_related = ("voyage",)
    search_fields = ("ville", "pays", "voyage__titre")
    list_filter = ("pays", "date_arrivee")
    autocomplete_fields = ("voyage",)
    inlines = (ActiviteInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_cout=Sum("activites__cout"))

    @admin.display(description="Coût des activités", ordering="_cout")
    def cout_activites(self, obj):
        return obj._cout or 0


@admin.register(Activite)
class ActiviteAdmin(admin.ModelAdmin):
    list_display = ("nom", "destination", "categorie", "date", "cout")
    list_select_related = ("destination",)
    search_fields = ("nom", "description", "destination__ville", "destination__voyage__titre")
    list_filter = ("categorie", "date", "destination__pays")
    autocomplete_fields = ("destination",)
    date_hierarchy = "date"


@admin.register(ParticipantVoyage)
class ParticipantVoyageAdmin(admin.ModelAdmin):
    list_display = ("utilisateur", "voyage", "role", "date_adhesion")
    list_select_related = ("utilisateur", "voyage")
    search_fields = ("utilisateur__username", "voyage__titre")
    list_filter = ("role",)
    autocomplete_fields = ("utilisateur", "voyage")


admin.site.site_header = "Administration TravelHub"
admin.site.site_title = "TravelHub"
admin.site.index_title = "Gestion des voyages"
