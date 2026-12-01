from django.conf import settings
from django.db import models

#table voyage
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

    def __str__(self):
        return self.titre

#table destination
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

    def __str__(self):
        return f"{self.ville}, {self.pays}"

#table activite
class Activite(models.Model):
    class Categorie(models.TextChoices):
        LOISIR = "loisir", "Loisir"
        AVENTURE = "aventure", "Aventure"
        GASTRONOMIE = "gastronomie", "Gastronomie"
        SHOPPING = "shopping", "Shopping"
        DETENTE = "detente", "Détente"
        DIVERTISSEMENT = "divertissement", "Divertissement"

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

    def __str__(self):
        return self.nom

#classe participant aux voayge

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
        constraints = [
            models.UniqueConstraint(
                fields=["voyage", "utilisateur"],
                name="participant_unique_par_voyage",
            ),
        ]

    def __str__(self):
        return f"{self.utilisateur} - {self.voyage} ({self.role})"