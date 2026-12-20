from unittest.mock import MagicMock, patch

import requests
from django.contrib.auth.models import User
from django.test import SimpleTestCase
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .countries import PaysIntrouvable, infos_pays
from .open_meteo import (
    DestinationIntrouvable,
    ServiceExterneError,
    geocoder,
    meteo,
)


def reponse(json_data, code=200):
    r = MagicMock()
    r.status_code = code
    r.json.return_value = json_data
    r.raise_for_status.side_effect = (
        requests.HTTPError(f"{code}") if code >= 400 else None
    )
    return r


class OpenMeteoTests(SimpleTestCase):
    @patch("Extern.open_meteo.requests.get")
    def test_geocoder_choisit_le_bon_pays(self, get):
        get.return_value = reponse({"results": [
            {"name": "Paris", "latitude": 33.6, "longitude": -95.5, "country": "États-Unis",
             "country_code": "US"},
            {"name": "Paris", "latitude": 48.85, "longitude": 2.35, "country": "France",
             "country_code": "FR"},
        ]})
        geo = geocoder("Paris", "france")
        self.assertEqual(geo["code_pays"], "FR")
        self.assertEqual(geo["latitude"], 48.85)

    @patch("Extern.open_meteo.requests.get")
    def test_geocoder_introuvable(self, get):
        get.return_value = reponse({"generationtime_ms": 0.1})  # pas de clé "results"
        with self.assertRaises(DestinationIntrouvable):
            geocoder("Xyzzyville")

    @patch("Extern.open_meteo.requests.get", side_effect=requests.ConnectionError("hors ligne"))
    def test_service_inaccessible(self, _get):
        with self.assertRaises(ServiceExterneError):
            geocoder("Paris")

    @patch("Extern.open_meteo.requests.get", side_effect=requests.Timeout())
    def test_delai_depasse(self, _get):
        with self.assertRaises(ServiceExterneError):
            meteo(1, 2)

    @patch("Extern.open_meteo.requests.get")
    def test_erreur_http(self, get):
        get.return_value = reponse({}, code=500)
        with self.assertRaises(ServiceExterneError):
            meteo(1, 2)

    @patch("Extern.open_meteo.requests.get")
    def test_meteo_transforme_les_donnees(self, get):
        get.return_value = reponse({
            "current": {"time": "2027-04-01T12:00", "temperature_2m": 21.5,
                        "precipitation": 0, "wind_speed_10m": 12, "weather_code": 2},
            "daily": {"time": ["2027-04-01"], "weather_code": [61],
                      "temperature_2m_max": [23], "temperature_2m_min": [14],
                      "precipitation_sum": [3.2], "wind_speed_10m_max": [20]},
            "hourly": {"beaucoup": "de données inutiles"},
        })
        m = meteo(48.85, 2.35)
        self.assertEqual(m["actuelle"]["temperature"], 21.5)
        self.assertEqual(m["actuelle"]["description"], "Partiellement nuageux")
        self.assertEqual(m["previsions"][0]["description"], "Pluie faible")
        self.assertNotIn("hourly", m)


class CountriesTests(SimpleTestCase):
    @patch("Extern.countries.requests.post")
    def test_infos_pays(self, post):
        post.return_value = reponse({"data": {"country": {
            "code": "CA", "name": "Canada", "native": "Canada", "capital": "Ottawa",
            "emoji": "🇨🇦", "currency": "CAD", "continent": {"code": "NA", "name": "North America"},
            "languages": [{"code": "en", "name": "English", "native": "English"},
                          {"code": "fr", "name": "French", "native": "Français"}],
        }}})
        pays = infos_pays("ca")
        self.assertEqual(pays["capitale"], "Ottawa")
        self.assertEqual(pays["langues"], ["English", "French"])
        self.assertEqual(pays["monnaies"], ["CAD"])
        # la requête envoyée est bien une requête GraphQL avec variable
        envoye = post.call_args.kwargs["json"]
        self.assertIn("country(code: $code)", envoye["query"])
        self.assertEqual(envoye["variables"], {"code": "CA"})

    @patch("Extern.countries.requests.post")
    def test_pays_introuvable(self, post):
        post.return_value = reponse({"data": {"country": None}})
        with self.assertRaises(PaysIntrouvable):
            infos_pays("ZZ")

    @patch("Extern.countries.requests.post")
    def test_erreur_graphql(self, post):
        post.return_value = reponse({"errors": [{"message": "Syntax Error"}]})
        with self.assertRaises(ServiceExterneError):
            infos_pays("CA")


class VuesExternesTests(APITestCase):
    def setUp(self):
        user = User.objects.create_user("u", password="MotDePasse!123")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")

    def test_parametre_ville_obligatoire(self):
        self.assertEqual(self.client.get("/api/externe/meteo/").status_code, 400)

    @patch("Extern.views.geocoder", side_effect=DestinationIntrouvable("introuvable"))
    def test_ville_introuvable_404(self, _g):
        self.assertEqual(self.client.get("/api/externe/meteo/?ville=zzz").status_code, 404)

    @patch("Extern.views.infos_pays", side_effect=ServiceExterneError("panne"))
    def test_service_indisponible_503(self, _p):
        self.assertEqual(self.client.get("/api/externe/pays/CA/").status_code, 503)
