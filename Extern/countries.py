"""Client de l'API publique Countries GraphQL (https://countries.trevorblades.com)."""
import requests

from .open_meteo import ServiceExterneError, TIMEOUT

COUNTRIES_URL = "https://countries.trevorblades.com/graphql"


class PaysIntrouvable(Exception):
    """Aucun pays ne correspond au code demandé."""


# On ne demande que les champs utiles à TravelHub (avantage de GraphQL).
REQUETE_PAYS = """
query Pays($code: ID!) {
  country(code: $code) {
    code
    name
    native
    capital
    emoji
    currency
    continent { code name }
    languages { code name native }
  }
}
"""


def executer(requete, variables=None):
    try:
        r = requests.post(
            COUNTRIES_URL,
            json={"query": requete, "variables": variables or {}},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        reponse = r.json()
    except requests.Timeout:
        raise ServiceExterneError("Countries GraphQL : délai d'attente dépassé.")
    except requests.RequestException as e:
        raise ServiceExterneError(f"Countries GraphQL indisponible : {e}")
    except ValueError:
        raise ServiceExterneError("Countries GraphQL : réponse invalide (JSON attendu).")

    # Une API GraphQL peut répondre 200 avec une liste d'erreurs.
    if reponse.get("errors"):
        messages = "; ".join(e.get("message", "") for e in reponse["errors"])
        raise ServiceExterneError(f"Countries GraphQL a retourné une erreur : {messages}")
    return reponse.get("data") or {}


def infos_pays(code_pays):
    """Retourne nom, capitale, continent, monnaie(s) et langues du pays (code ISO2)."""
    if not code_pays:
        raise PaysIntrouvable("Code de pays manquant.")

    data = executer(REQUETE_PAYS, {"code": code_pays.strip().upper()})
    pays = data.get("country")
    if not pays:
        raise PaysIntrouvable(f"Aucun pays trouvé pour le code « {code_pays} ».")

    monnaies = [m for m in (pays.get("currency") or "").split(",") if m]
    return {
        "code": pays["code"],
        "nom": pays["name"],
        "nom_local": pays.get("native"),
        "drapeau": pays.get("emoji"),
        "capitale": pays.get("capital"),
        "continent": (pays.get("continent") or {}).get("name"),
        "monnaies": monnaies,
        "langues": [l["name"] for l in pays.get("languages") or []],
    }
