"""Orchestration : combine les données PostgreSQL avec Open-Meteo (REST)
et Countries (GraphQL) pour produire la fiche détaillée d'une destination."""
from django.core.cache import cache
from django.db.models import Sum

from .countries import PaysIntrouvable, infos_pays
from .open_meteo import (
    AucuneDonnee,
    DestinationIntrouvable,
    ServiceExterneError,
    geocoder,
    meteo,
)

DUREE_CACHE = 60 * 15  # 15 minutes : évite d'appeler les services à chaque requête


def _avec_cache(cle, fonction, *args):
    resultat = cache.get(cle)
    if resultat is None:
        resultat = fonction(*args)
        cache.set(cle, resultat, DUREE_CACHE)
    return resultat


def _donnees_internes(destination):
    voyage = destination.voyage
    activites = destination.activites.all()
    return {
        "id": destination.id,
        "ville": destination.ville,
        "pays": destination.pays,
        "date_arrivee": destination.date_arrivee,
        "date_depart": destination.date_depart,
        "nb_nuits": (destination.date_depart - destination.date_arrivee).days,
        "voyage": {"id": voyage.id, "titre": voyage.titre, "statut": voyage.statut},
        "activites": [
            {
                "id": a.id,
                "nom": a.nom,
                "categorie": a.categorie,
                "date": a.date,
                "cout": a.cout,
            }
            for a in activites
        ],
        "cout_activites": activites.aggregate(total=Sum("cout"))["total"] or 0,
    }


def agreger_destination(destination):
    """Ne lève pas d'exception : si un service échoue, sa section vaut None
    et la raison est indiquée dans « erreurs » (dégradation gracieuse)."""
    resultat = {
        "destination": _donnees_internes(destination),
        "geolocalisation": None,
        "meteo": None,
        "pays": None,
        "erreurs": {},
        "sources": {
            "destination": "PostgreSQL (TravelHub)",
            "geolocalisation": "Open-Meteo Geocoding API (REST)",
            "meteo": "Open-Meteo Forecast API (REST)",
            "pays": "Countries API (GraphQL)",
        },
    }

    # 1. Géocodage (REST)
    try:
        geo = _avec_cache(
            f"geo:{destination.ville.lower()}:{destination.pays.lower()}",
            geocoder, destination.ville, destination.pays,
        )
        resultat["geolocalisation"] = geo
    except DestinationIntrouvable as e:
        resultat["erreurs"]["geolocalisation"] = str(e)
        geo = None
    except ServiceExterneError as e:
        resultat["erreurs"]["geolocalisation"] = str(e)
        geo = None

    # 2. Météo (REST), à partir des coordonnées obtenues
    if geo:
        try:
            resultat["meteo"] = _avec_cache(
                f"meteo:{geo['latitude']}:{geo['longitude']}",
                meteo, geo["latitude"], geo["longitude"],
            )
        except (AucuneDonnee, ServiceExterneError) as e:
            resultat["erreurs"]["meteo"] = str(e)
    else:
        resultat["erreurs"]["meteo"] = "Coordonnées inconnues : météo non disponible."

    # 3. Pays (GraphQL), à partir du code ISO retourné par le géocodage
    code_pays = geo.get("code_pays") if geo else None
    if code_pays:
        try:
            resultat["pays"] = _avec_cache(f"pays:{code_pays}", infos_pays, code_pays)
        except (PaysIntrouvable, ServiceExterneError) as e:
            resultat["erreurs"]["pays"] = str(e)
    else:
        resultat["erreurs"]["pays"] = "Code de pays inconnu : informations non disponibles."

    return resultat
