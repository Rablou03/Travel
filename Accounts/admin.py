from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from Travelapp.models import ParticipantVoyage


class ParticipationInline(admin.TabularInline):
    """Voyages auxquels l'utilisateur participe, visibles depuis sa fiche."""
    model = ParticipantVoyage
    fk_name = "utilisateur"
    extra = 0
    autocomplete_fields = ("voyage",)
    readonly_fields = ("date_adhesion",)
    verbose_name_plural = "Participations aux voyages"


admin.site.unregister(User)


@admin.register(User)
class UtilisateurAdmin(UserAdmin):
    inlines = (ParticipationInline,)
    list_display = ("username", "email", "first_name", "last_name", "is_staff", "date_joined")
