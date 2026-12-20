import json
from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Activite, Destination, ParticipantVoyage, Voyage


class BaseTravelHub(APITestCase):
    """Jeu de données : alice (propriétaire), bob (éditeur), carl (lecteur), eve (étrangère)."""

    def setUp(self):
        self.alice = User.objects.create_user("alice", password="MotDePasse!123")
        self.bob = User.objects.create_user("bob", password="MotDePasse!123")
        self.carl = User.objects.create_user("carl", password="MotDePasse!123")
        self.eve = User.objects.create_user("eve", password="MotDePasse!123")

        self.voyage = Voyage.objects.create(
            titre="Japon", date_debut=date(2027, 4, 1), date_fin=date(2027, 4, 20),
            proprietaire=self.alice,
        )
        self.tokyo = Destination.objects.create(
            voyage=self.voyage, ville="Tokyo", pays="Japon",
            date_arrivee=date(2027, 4, 1), date_depart=date(2027, 4, 10),
        )
        self.sushi = Activite.objects.create(
            destination=self.tokyo, nom="Atelier sushi", categorie="gastronomie",
            date=date(2027, 4, 3), cout=80,
        )
        ParticipantVoyage.objects.create(voyage=self.voyage, utilisateur=self.bob, role="editeur")
        ParticipantVoyage.objects.create(voyage=self.voyage, utilisateur=self.carl, role="lecteur")

    def connecter(self, user):
        jeton = RefreshToken.for_user(user).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {jeton}")


# ---------------------------------------------------------------------------
# Authentification
# ---------------------------------------------------------------------------

class AuthentificationTests(BaseTravelHub):
    def test_sans_jeton_401(self):
        self.assertEqual(self.client.get("/api/voyages/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_jeton_invalide_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer faux.jeton.123")
        self.assertEqual(self.client.get("/api/voyages/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_retourne_des_jetons(self):
        r = self.client.post("/api/auth/login/", {"username": "alice", "password": "MotDePasse!123"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)
        self.assertIn("refresh", r.data)


# ---------------------------------------------------------------------------
# CRUD des voyages
# ---------------------------------------------------------------------------

class VoyageCrudTests(BaseTravelHub):
    def test_creer_voyage(self):
        self.connecter(self.eve)
        r = self.client.post("/api/voyages/", {
            "titre": "Islande", "date_debut": "2027-07-01", "date_fin": "2027-07-10",
        })
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["proprietaire"]["username"], "eve")
        self.assertEqual(r.data["statut"], "planifie")

    def test_le_proprietaire_ne_peut_pas_etre_impose(self):
        self.connecter(self.eve)
        r = self.client.post("/api/voyages/", {
            "titre": "X", "date_debut": "2027-07-01", "date_fin": "2027-07-10",
            "proprietaire": self.alice.id,
        })
        self.assertEqual(Voyage.objects.get(pk=r.data["id"]).proprietaire, self.eve)

    def test_liste_contient_voyages_possedes_et_participes(self):
        self.connecter(self.bob)
        Voyage.objects.create(titre="Perso", date_debut=date(2027, 1, 1),
                              date_fin=date(2027, 1, 2), proprietaire=self.bob)
        r = self.client.get("/api/voyages/")
        titres = {v["titre"] for v in r.data["results"]}
        self.assertEqual(titres, {"Japon", "Perso"})

    def test_detail_voyage_imbrique(self):
        self.connecter(self.alice)
        r = self.client.get(f"/api/voyages/{self.voyage.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["destinations"][0]["ville"], "Tokyo")
        self.assertEqual(r.data["destinations"][0]["activites"][0]["nom"], "Atelier sushi")
        self.assertEqual(len(r.data["participations"]), 2)
        self.assertEqual(float(r.data["cout_total"]), 80.0)

    def test_modifier_et_supprimer(self):
        self.connecter(self.alice)
        r = self.client.patch(f"/api/voyages/{self.voyage.id}/", {"statut": "en_cours"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["statut"], "en_cours")
        r = self.client.delete(f"/api/voyages/{self.voyage.id}/")
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Destination.objects.filter(pk=self.tokyo.pk).exists())  # cascade

    def test_voyage_inexistant_404(self):
        self.connecter(self.alice)
        self.assertEqual(self.client.get("/api/voyages/999999/").status_code, 404)

    def test_filtrage_et_tri(self):
        self.connecter(self.alice)
        Voyage.objects.create(titre="Annulé", statut="annule", date_debut=date(2026, 1, 1),
                              date_fin=date(2026, 1, 5), proprietaire=self.alice)
        r = self.client.get("/api/voyages/?statut=annule")
        self.assertEqual([v["titre"] for v in r.data["results"]], ["Annulé"])
        r = self.client.get("/api/voyages/?ordering=-date_debut")
        self.assertEqual([v["titre"] for v in r.data["results"]], ["Japon", "Annulé"])
        r = self.client.get("/api/voyages/?pays=japon")
        self.assertEqual([v["titre"] for v in r.data["results"]], ["Japon"])
        r = self.client.get("/api/voyages/?search=tokyo")
        self.assertEqual(r.data["count"], 1)

    def test_budget(self):
        self.connecter(self.carl)
        r = self.client.get(f"/api/voyages/{self.voyage.id}/budget/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(float(r.data["total"]), 80.0)
        self.assertEqual(r.data["par_categorie"][0]["categorie"], "gastronomie")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

class ValidationTests(BaseTravelHub):
    def setUp(self):
        super().setUp()
        self.connecter(self.alice)

    def test_fin_avant_debut(self):
        r = self.client.post("/api/voyages/", {
            "titre": "X", "date_debut": "2027-07-10", "date_fin": "2027-07-01",
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("date_fin", r.data)

    def test_statut_invalide(self):
        r = self.client.patch(f"/api/voyages/{self.voyage.id}/", {"statut": "perdu"})
        self.assertEqual(r.status_code, 400)

    def test_destination_hors_dates_du_voyage(self):
        r = self.client.post("/api/destinations/", {
            "voyage": self.voyage.id, "ville": "Kyoto", "pays": "Japon",
            "date_arrivee": "2027-03-25", "date_depart": "2027-04-05",
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("date_arrivee", r.data)

    def test_activite_hors_dates_et_cout_negatif(self):
        r = self.client.post("/api/activites/", {
            "destination": self.tokyo.id, "nom": "Karaoké", "categorie": "divertissement",
            "date": "2027-04-15", "cout": "-5",
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("cout", r.data)

        r = self.client.post("/api/activites/", {
            "destination": self.tokyo.id, "nom": "Karaoké", "categorie": "divertissement",
            "date": "2027-04-15", "cout": "20",
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("date", r.data)

    def test_reduire_voyage_qui_exclurait_une_destination(self):
        r = self.client.patch(f"/api/voyages/{self.voyage.id}/", {"date_debut": "2027-04-05"})
        self.assertEqual(r.status_code, 400)

    def test_participant_en_double_ou_proprietaire(self):
        r = self.client.post("/api/participants/", {"voyage": self.voyage.id, "utilisateur": self.bob.id})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/participants/", {"voyage": self.voyage.id, "utilisateur": self.alice.id})
        self.assertEqual(r.status_code, 400)

    def test_contrainte_en_base(self):
        """Même sans passer par l'API, PostgreSQL refuse des dates incohérentes."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            Voyage.objects.create(titre="X", date_debut=date(2027, 5, 2),
                                  date_fin=date(2027, 5, 1), proprietaire=self.alice)


# ---------------------------------------------------------------------------
# Permissions (Broken Access Control)
# ---------------------------------------------------------------------------

class PermissionTests(BaseTravelHub):
    def test_etranger_ne_voit_rien(self):
        self.connecter(self.eve)
        self.assertEqual(self.client.get("/api/voyages/").data["count"], 0)
        self.assertEqual(self.client.get(f"/api/voyages/{self.voyage.id}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/destinations/{self.tokyo.id}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/activites/{self.sushi.id}/").status_code, 404)

    def test_etranger_ne_peut_ni_modifier_ni_supprimer(self):
        self.connecter(self.eve)
        r = self.client.patch(f"/api/voyages/{self.voyage.id}/", {"titre": "Piraté"})
        self.assertEqual(r.status_code, 404)
        r = self.client.delete(f"/api/voyages/{self.voyage.id}/")
        self.assertEqual(r.status_code, 404)
        self.assertTrue(Voyage.objects.filter(pk=self.voyage.pk).exists())

    def test_etranger_ne_peut_pas_ajouter_destination(self):
        self.connecter(self.eve)
        r = self.client.post("/api/destinations/", {
            "voyage": self.voyage.id, "ville": "Kyoto", "pays": "Japon",
            "date_arrivee": "2027-04-11", "date_depart": "2027-04-15",
        })
        self.assertEqual(r.status_code, 403)

    def test_lecteur_lecture_seule(self):
        self.connecter(self.carl)
        self.assertEqual(self.client.get(f"/api/voyages/{self.voyage.id}/").status_code, 200)
        r = self.client.patch(f"/api/activites/{self.sushi.id}/", {"cout": "10"})
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/activites/", {
            "destination": self.tokyo.id, "nom": "Temple", "date": "2027-04-04",
        })
        self.assertEqual(r.status_code, 403)

    def test_editeur_gere_destinations_et_activites(self):
        self.connecter(self.bob)
        r = self.client.post("/api/destinations/", {
            "voyage": self.voyage.id, "ville": "Kyoto", "pays": "Japon",
            "date_arrivee": "2027-04-11", "date_depart": "2027-04-15",
        })
        self.assertEqual(r.status_code, 201)
        r = self.client.patch(f"/api/activites/{self.sushi.id}/", {"cout": "95.50"})
        self.assertEqual(r.status_code, 200)

    def test_editeur_ne_modifie_pas_le_voyage_ni_les_participants(self):
        self.connecter(self.bob)
        r = self.client.patch(f"/api/voyages/{self.voyage.id}/", {"titre": "Autre"})
        self.assertEqual(r.status_code, 403)
        r = self.client.delete(f"/api/voyages/{self.voyage.id}/")
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/participants/", {"voyage": self.voyage.id, "utilisateur": self.eve.id})
        self.assertEqual(r.status_code, 403)

    def test_deplacer_destination_vers_voyage_d_autrui_interdit(self):
        autre = Voyage.objects.create(titre="Eve", date_debut=date(2027, 4, 1),
                                      date_fin=date(2027, 4, 30), proprietaire=self.eve)
        self.connecter(self.alice)
        r = self.client.patch(f"/api/destinations/{self.tokyo.id}/", {"voyage": autre.id})
        self.assertEqual(r.status_code, 403)

    def test_proprietaire_gere_les_participants(self):
        self.connecter(self.alice)
        r = self.client.post("/api/participants/", {
            "voyage": self.voyage.id, "utilisateur": self.eve.id, "role": "editeur",
        })
        self.assertEqual(r.status_code, 201)
        self.connecter(self.eve)
        self.assertEqual(self.client.get(f"/api/voyages/{self.voyage.id}/").status_code, 200)


# ---------------------------------------------------------------------------
# Transaction
# ---------------------------------------------------------------------------

class TransactionTests(BaseTravelHub):
    def setUp(self):
        super().setUp()
        self.connecter(self.eve)

    def donnees(self, date_activite):
        return {
            "titre": "Italie", "date_debut": "2027-09-01", "date_fin": "2027-09-10",
            "destinations": [
                {"ville": "Rome", "pays": "Italie", "date_arrivee": "2027-09-01",
                 "date_depart": "2027-09-05",
                 "activites": [{"nom": "Colisée", "categorie": "culture",
                                "date": "2027-09-02", "cout": "25"}]},
                {"ville": "Florence", "pays": "Italie", "date_arrivee": "2027-09-05",
                 "date_depart": "2027-09-10",
                 "activites": [{"nom": "Offices", "categorie": "culture",
                                "date": date_activite, "cout": "30"}]},
            ],
        }

    def test_creation_complete(self):
        r = self.client.post("/api/voyages/complet/", self.donnees("2027-09-06"), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(len(r.data["destinations"]), 2)
        self.assertEqual(Activite.objects.filter(destination__voyage_id=r.data["id"]).count(), 2)

    def test_rollback_si_un_element_est_invalide(self):
        avant = (Voyage.objects.count(), Destination.objects.count(), Activite.objects.count())
        # la 2e activité est hors des dates de Florence : tout doit être annulé
        r = self.client.post("/api/voyages/complet/", self.donnees("2027-09-20"), format="json")
        self.assertEqual(r.status_code, 400)
        apres = (Voyage.objects.count(), Destination.objects.count(), Activite.objects.count())
        self.assertEqual(avant, apres)


# ---------------------------------------------------------------------------
# Agrégation (services externes simulés)
# ---------------------------------------------------------------------------

GEO = {"nom": "Tokyo", "latitude": 35.68, "longitude": 139.69, "pays": "Japon",
       "code_pays": "JP", "region": "Tokyo", "fuseau_horaire": "Asia/Tokyo", "population": 1}
METEO = {"actuelle": {"temperature": 18.0}, "unites": {}, "previsions": []}
PAYS = {"code": "JP", "nom": "Japan", "capitale": "Tokyo", "continent": "Asia",
        "monnaies": ["JPY"], "langues": ["Japanese"]}


class AgregationTests(BaseTravelHub):
    def setUp(self):
        super().setUp()
        cache.clear()  # pas de résultats externes mis en cache d'un test à l'autre

    @patch("Extern.services.infos_pays", return_value=PAYS)
    @patch("Extern.services.meteo", return_value=METEO)
    @patch("Extern.services.geocoder", return_value=GEO)
    def test_details_combine_les_trois_sources(self, _geo, _meteo, _pays):
        self.connecter(self.carl)
        r = self.client.get(f"/api/destinations/{self.tokyo.id}/details/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["destination"]["ville"], "Tokyo")
        self.assertEqual(r.data["geolocalisation"]["code_pays"], "JP")
        self.assertEqual(r.data["meteo"]["actuelle"]["temperature"], 18.0)
        self.assertEqual(r.data["pays"]["capitale"], "Tokyo")
        self.assertEqual(r.data["erreurs"], {})

    @patch("Extern.services.geocoder")
    def test_destination_introuvable_degradation(self, geo):
        from Extern.open_meteo import DestinationIntrouvable
        geo.side_effect = DestinationIntrouvable("Aucune destination trouvée")
        self.connecter(self.alice)
        r = self.client.get(f"/api/destinations/{self.tokyo.id}/details/")
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.data["meteo"])
        self.assertIn("geolocalisation", r.data["erreurs"])
        self.assertEqual(r.data["destination"]["ville"], "Tokyo")  # données internes toujours là

    def test_details_interdit_aux_etrangers(self):
        self.connecter(self.eve)
        r = self.client.get(f"/api/destinations/{self.tokyo.id}/details/")
        self.assertEqual(r.status_code, 404)


# ---------------------------------------------------------------------------
# API GraphQL
# ---------------------------------------------------------------------------

class GraphQLTests(BaseTravelHub):
    def gql(self, requete, variables=None, user=None):
        entetes = {}
        if user:
            entetes["HTTP_AUTHORIZATION"] = f"Bearer {RefreshToken.for_user(user).access_token}"
        self.client.credentials()
        r = self.client.post("/graphql/", data=json.dumps({"query": requete, "variables": variables or {}}),
                             content_type="application/json", **entetes)
        return r.json()

    def test_requete_imbriquee(self):
        res = self.gql("""{ voyages { titre monRole destinations { ville activites { nom cout } } } }""",
                       user=self.bob)
        self.assertNotIn("errors", res)
        v = res["data"]["voyages"][0]
        self.assertEqual(v["monRole"], "editeur")
        self.assertEqual(v["destinations"][0]["activites"][0]["nom"], "Atelier sushi")

    def test_anonyme_refuse(self):
        res = self.gql("{ voyages { titre } }")
        self.assertIn("Authentification requise", res["errors"][0]["message"])

    def test_etranger_ne_voit_pas_le_voyage(self):
        res = self.gql("query($id: ID!){ voyage(id: $id) { titre } }", {"id": self.voyage.id}, user=self.eve)
        self.assertIn("introuvable", res["errors"][0]["message"])

    def test_mutations_crud(self):
        res = self.gql("""mutation { creerVoyage(titre: "Maroc", dateDebut: "2027-10-01",
                          dateFin: "2027-10-08") { voyage { id titre statut } } }""", user=self.eve)
        self.assertNotIn("errors", res, res)
        vid = res["data"]["creerVoyage"]["voyage"]["id"]

        res = self.gql("""mutation($id: ID!) { creerDestination(voyageId: $id, ville: "Marrakech",
                          pays: "Maroc", dateArrivee: "2027-10-01", dateDepart: "2027-10-05")
                          { destination { id ville } } }""", {"id": vid}, user=self.eve)
        self.assertNotIn("errors", res, res)

        res = self.gql("""mutation($id: ID!) { modifierVoyage(id: $id, statut: "en_cours")
                          { voyage { statut } } }""", {"id": vid}, user=self.eve)
        self.assertEqual(res["data"]["modifierVoyage"]["voyage"]["statut"], "en_cours")

        res = self.gql("mutation($id: ID!) { supprimerVoyage(id: $id) { ok } }", {"id": vid}, user=self.eve)
        self.assertTrue(res["data"]["supprimerVoyage"]["ok"])
        self.assertFalse(Voyage.objects.filter(pk=vid).exists())

    def test_mutation_validation(self):
        res = self.gql("""mutation { creerVoyage(titre: "X", dateDebut: "2027-10-08",
                          dateFin: "2027-10-01") { voyage { id } } }""", user=self.eve)
        self.assertIn("Données invalides", res["errors"][0]["message"])

    def test_mutation_permission(self):
        res = self.gql("mutation($id: ID!) { supprimerVoyage(id: $id) { ok } }",
                       {"id": self.voyage.id}, user=self.bob)
        self.assertIn("droits", res["errors"][0]["message"])
        self.assertTrue(Voyage.objects.filter(pk=self.voyage.pk).exists())

    def test_type_utilisateur_n_expose_pas_le_mot_de_passe(self):
        res = self.gql("{ moi { username password } }", user=self.alice)
        self.assertIn("errors", res)
