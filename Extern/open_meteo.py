import requests
GEOCODING_URL="https://geocoding-api.open-meteo.com/v1/search"
class DestinationIntrouvable(Exception):
    pass


def geocoder(ville):
    r = requests.get(GEOCODING_URL, params={"name": ville, "count": 1, "language": "fr"})
    donnees = r.json()

    resultats = donnees.get("results") or []   # liste vide si la clé est absente
    if not resultats:
        raise DestinationIntrouvable(f"Aucune destination trouvée pour {ville}.")

    premier = resultats[0]
    return {
        "nom": premier["name"],
        "latitude": premier["latitude"],
        "longitude":premier['longitude'],
        "pays": premier['country'],        
        "code_pays": premier['country_code']
    }