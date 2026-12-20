"""Client de l'API REST publique Open-Meteo (géocodage + météo)."""
import unicodedata

import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 5  # secondes


class DestinationIntrouvable(Exception):
    """Open-Meteo ne connaît pas cette ville."""


class ServiceExterneError(Exception):
    """Le service externe est inaccessible ou a répondu une erreur."""


class AucuneDonnee(Exception):
    """Le service a répondu, mais sans les données attendues."""


# Codes météo WMO utilisés par Open-Meteo
CODES_METEO = {
    0: "Ciel dégagé",
    1: "Principalement dégagé", 2: "Partiellement nuageux", 3: "Couvert",
    45: "Brouillard", 48: "Brouillard givrant",
    51: "Bruine légère", 53: "Bruine modérée", 55: "Bruine dense",
    56: "Bruine verglaçante légère", 57: "Bruine verglaçante dense",
    61: "Pluie faible", 63: "Pluie modérée", 65: "Pluie forte",
    66: "Pluie verglaçante légère", 67: "Pluie verglaçante forte",
    71: "Neige faible", 73: "Neige modérée", 75: "Neige forte", 77: "Grains de neige",
    80: "Averses faibles", 81: "Averses modérées", 82: "Averses violentes",
    85: "Averses de neige faibles", 86: "Averses de neige fortes",
    95: "Orage", 96: "Orage avec grêle légère", 99: "Orage avec grêle forte",
}


def description_meteo(code):
    return CODES_METEO.get(code, "Inconnu") if code is not None else None


def _normaliser(texte):
    """Minuscules, sans accents : « Canadá » == « canada »."""
    texte = unicodedata.normalize("NFKD", texte or "")
    return "".join(c for c in texte if not unicodedata.combining(c)).strip().lower()


def _get(url, params, contexte):
    try:
        r = requests.get(url, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()
    except requests.Timeout:
        raise ServiceExterneError(f"{contexte} : délai d'attente dépassé.")
    except requests.RequestException as e:
        raise ServiceExterneError(f"{contexte} indisponible : {e}")
    except ValueError:
        raise ServiceExterneError(f"{contexte} : réponse invalide (JSON attendu).")


def geocoder(ville, pays=None):
    """Retourne les coordonnées de la ville. Si `pays` est donné, on privilégie
    le résultat situé dans ce pays (plusieurs villes portent le même nom)."""
    if not ville or not ville.strip():
        raise DestinationIntrouvable("Le nom de la ville est vide.")

    donnees = _get(
        GEOCODING_URL,
        {"name": ville.strip(), "count": 10, "language": "fr", "format": "json"},
        "Géocodage",
    )
    resultats = donnees.get("results") or []
    if not resultats:
        raise DestinationIntrouvable(f"Aucune destination trouvée pour « {ville} ».")

    choisi = resultats[0]
    if pays:
        cible = _normaliser(pays)
        for res in resultats:
            if cible in (_normaliser(res.get("country")), _normaliser(res.get("country_code"))):
                choisi = res
                break

    return {
        "nom": choisi["name"],
        "latitude": choisi["latitude"],
        "longitude": choisi["longitude"],
        "pays": choisi.get("country"),
        "code_pays": choisi.get("country_code"),
        "region": choisi.get("admin1"),
        "fuseau_horaire": choisi.get("timezone"),
        "population": choisi.get("population"),
    }


def meteo(latitude, longitude, jours=7):
    """Météo actuelle + prévisions quotidiennes (seulement les champs utiles)."""
    donnees = _get(
        FORECAST_URL,
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,precipitation,wind_speed_10m,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                     "precipitation_sum,wind_speed_10m_max",
            "forecast_days": jours,
            "timezone": "auto",
        },
        "Météo",
    )

    courant = donnees.get("current")
    if not courant:
        raise AucuneDonnee("Aucune donnée météo disponible pour ces coordonnées.")

    quotidien = donnees.get("daily") or {}
    previsions = []
    for i, jour in enumerate(quotidien.get("time", [])):
        def valeur(cle):
            liste = quotidien.get(cle) or []
            return liste[i] if i < len(liste) else None

        previsions.append({
            "date": jour,
            "description": description_meteo(valeur("weather_code")),
            "temperature_min": valeur("temperature_2m_min"),
            "temperature_max": valeur("temperature_2m_max"),
            "precipitation": valeur("precipitation_sum"),
            "vent_max": valeur("wind_speed_10m_max"),
        })

    return {
        "actuelle": {
            "heure": courant.get("time"),
            "temperature": courant.get("temperature_2m"),
            "precipitation": courant.get("precipitation"),
            "vent": courant.get("wind_speed_10m"),
            "code_meteo": courant.get("weather_code"),
            "description": description_meteo(courant.get("weather_code")),
        },
        "unites": {
            "temperature": "°C",
            "precipitation": "mm",
            "vent": "km/h",
        },
        "previsions": previsions,
    }
