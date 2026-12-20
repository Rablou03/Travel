from django.contrib.auth.models import User
from rest_framework.test import APITestCase


class InscriptionTests(APITestCase):
    URL = "/api/auth/authentification/"

    def test_inscription_ok(self):
        r = self.client.post(self.URL, {
            "username": "nouveau", "email": "n@exemple.com",
            "password": "Voyage!2027xyz", "password_confirm": "Voyage!2027xyz",
        })
        self.assertEqual(r.status_code, 201)
        self.assertNotIn("password", r.data)  # jamais renvoyé
        self.assertTrue(User.objects.get(username="nouveau").check_password("Voyage!2027xyz"))

    def test_mots_de_passe_differents(self):
        r = self.client.post(self.URL, {
            "username": "x", "email": "x@exemple.com",
            "password": "Voyage!2027xyz", "password_confirm": "Autre!2027xyz",
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("password_confirm", r.data)

    def test_mot_de_passe_trop_faible(self):
        r = self.client.post(self.URL, {
            "username": "x", "email": "x@exemple.com",
            "password": "123", "password_confirm": "123",
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("password", r.data)

    def test_profil_moi(self):
        User.objects.create_user("moi", password="Voyage!2027xyz")
        r = self.client.post("/api/auth/login/", {"username": "moi", "password": "Voyage!2027xyz"})
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        r = self.client.get("/api/auth/moi/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["username"], "moi")
        self.assertEqual(r.data["nb_voyages_possedes"], 0)
