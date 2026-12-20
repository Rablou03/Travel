from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


# table voyage
class Voyage(models.Model):
    class Statut(models.TextChoices):
        PLANIFIE = "planifie", "Planifié"
        EN_COURS = "en_cours", "En cours"
        TERMINE = "termine", "Terminé"
        ANNULE = "annule", "Annulé"

    titre = models.CharField(max_length=250)
    description = models.TextField(blank=True)
    date_debut = models.DateField()
    date_fin = models.DateField()
    statut = models.CharField(max_length=30, choices=Statut.choices, default=Statut.PLANIFIE)
    proprietaire = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="voyages_possedes",
    )
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="ParticipantVoyage",
        related_name="voyages_participes",
    )
    date_creation = models.DateTimeField(default=timezone.now, editable=False)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date_debut", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(date_fin__gte=F("date_debut")),
                name="voyage_fin_apres_debut",
            ),
        ]

    def clean(self):
        if self.date_debut and self.date_fin and self.date_fin < self.date_debut:
            raise ValidationError(
                {"date_fin": "La date de fin ne peut pas précéder la date de début."}
            )
        # Si le voyage existe déjà, ses destinations doivent rester dans les nouvelles dates.
        if self.pk and self.date_debut and self.date_fin:
            hors_dates = self.destinations.filter(
                Q(date_arrivee__lt=self.date_debut) | Q(date_depart__gt=self.date_fin)
            )
            if hors_dates.exists():
                raise ValidationError(
                    "Certaines destinations ne sont plus comprises dans les dates du voyage : "
                    + ", ".join(str(d) for d in hors_dates)
                )

    def __str__(self):
        return self.titre


# table destination
class Destination(models.Model):
    voyage = models.ForeignKey(
        Voyage,
        on_delete=models.CASCADE,
        related_name="destinations",
    )
    ville = models.CharField(max_length=100)
    pays = models.CharField(max_length=100)
    date_arrivee = models.DateField()
    date_depart = models.DateField()

    class Meta:
        ordering = ["date_arrivee", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(date_depart__gte=F("date_arrivee")),
                name="destination_depart_apres_arrivee",
            ),
        ]

    def clean(self):
        erreurs = {}
        if self.date_arrivee and self.date_depart and self.date_depart < self.date_arrivee:
            erreurs["date_depart"] = "La date de départ ne peut pas précéder la date d'arrivée."
        voyage = self.voyage if self.voyage_id else None
        if voyage:
            if self.date_arrivee and self.date_arrivee < voyage.date_debut:
                erreurs["date_arrivee"] = "L'arrivée doit être comprise dans les dates du voyage."
            if self.date_depart and self.date_depart > voyage.date_fin:
                erreurs["date_depart"] = "Le départ doit être compris dans les dates du voyage."
        if self.pk and self.date_arrivee and self.date_depart:
            hors_dates = self.activites.filter(
                Q(date__lt=self.date_arrivee) | Q(date__gt=self.date_depart)
            )
            if hors_dates.exists():
                erreurs.setdefault(
                    "date_arrivee",
                    "Certaines activités ne sont plus comprises dans les dates de la destination.",
                )
        if erreurs:
            raise ValidationError(erreurs)

    def __str__(self):
        return f"{self.ville}, {self.pays}"


# table activite
class Activite(models.Model):
    class Categorie(models.TextChoices):
        LOISIR = "loisir", "Loisir"
        AVENTURE = "aventure", "Aventure"
        GASTRONOMIE = "gastronomie", "Gastronomie"
        SHOPPING = "shopping", "Shopping"
        DETENTE = "detente", "Détente"
        DIVERTISSEMENT = "divertissement", "Divertissement"
        CULTURE = "culture", "Culture"

    destination = models.ForeignKey(
        Destination,
        on_delete=models.CASCADE,
        related_name="activites",
    )
    nom = models.CharField(max_length=250)
    description = models.TextField(blank=True)
    categorie = models.CharField(max_length=30, choices=Categorie.choices, default=Categorie.LOISIR)
    date = models.DateField()
    cout = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    class Meta:
        ordering = ["date", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(cout__gte=0), name="activite_cout_positif"),
        ]

    def clean(self):
        erreurs = {}
        if self.cout is not None and self.cout < 0:
            erreurs["cout"] = "Le coût ne peut pas être négatif."
        destination = self.destination if self.destination_id else None
        if destination and self.date:
            if self.date < destination.date_arrivee or self.date > destination.date_depart:
                erreurs["date"] = "La date doit être comprise dans les dates de la destination."
        if erreurs:
            raise ValidationError(erreurs)

    def __str__(self):
        return self.nom


# participants aux voyages (table d'association avec informations supplémentaires)
class ParticipantVoyage(models.Model):
    class Role(models.TextChoices):
        EDITEUR = "editeur", "Éditeur"
        LECTEUR = "lecteur", "Lecteur"

    voyage = models.ForeignKey(Voyage, on_delete=models.CASCADE, related_name="participations")
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="participations",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.LECTEUR)
    date_adhesion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date_adhesion", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["voyage", "utilisateur"],
                name="participant_unique_par_voyage",
            ),
        ]

    def clean(self):
        if self.voyage_id and self.utilisateur_id and self.voyage.proprietaire_id == self.utilisateur_id:
            raise ValidationError(
                {"utilisateur": "Le propriétaire fait déjà partie du voyage."}
            )

    def __str__(self):
        return f"{self.utilisateur} - {self.voyage} ({self.role})"
