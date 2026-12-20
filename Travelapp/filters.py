import django_filters

from .models import Voyage, Destination, Activite, ParticipantVoyage


class VoyageFilter(django_filters.FilterSet):
    titre = django_filters.CharFilter(lookup_expr="icontains")
    debut_apres = django_filters.DateFilter(field_name="date_debut", lookup_expr="gte")
    debut_avant = django_filters.DateFilter(field_name="date_debut", lookup_expr="lte")
    fin_apres = django_filters.DateFilter(field_name="date_fin", lookup_expr="gte")
    fin_avant = django_filters.DateFilter(field_name="date_fin", lookup_expr="lte")
    pays = django_filters.CharFilter(
        field_name="destinations__pays", lookup_expr="icontains", distinct=True
    )
    proprietaire_moi = django_filters.BooleanFilter(method="filtrer_proprietaire")

    class Meta:
        model = Voyage
        fields = ["statut"]

    def filtrer_proprietaire(self, queryset, name, value):
        user = self.request.user
        if value is True:
            return queryset.filter(proprietaire=user)
        if value is False:
            return queryset.exclude(proprietaire=user)
        return queryset


class DestinationFilter(django_filters.FilterSet):
    ville = django_filters.CharFilter(lookup_expr="icontains")
    pays = django_filters.CharFilter(lookup_expr="icontains")
    arrivee_apres = django_filters.DateFilter(field_name="date_arrivee", lookup_expr="gte")
    depart_avant = django_filters.DateFilter(field_name="date_depart", lookup_expr="lte")

    class Meta:
        model = Destination
        fields = ["voyage"]


class ActiviteFilter(django_filters.FilterSet):
    nom = django_filters.CharFilter(lookup_expr="icontains")
    cout_min = django_filters.NumberFilter(field_name="cout", lookup_expr="gte")
    cout_max = django_filters.NumberFilter(field_name="cout", lookup_expr="lte")
    date_apres = django_filters.DateFilter(field_name="date", lookup_expr="gte")
    date_avant = django_filters.DateFilter(field_name="date", lookup_expr="lte")
    voyage = django_filters.NumberFilter(field_name="destination__voyage")

    class Meta:
        model = Activite
        fields = ["destination", "categorie"]


class ParticipantVoyageFilter(django_filters.FilterSet):
    class Meta:
        model = ParticipantVoyage
        fields = ["voyage", "role", "utilisateur"]
