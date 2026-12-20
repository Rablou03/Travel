# TravelHub — Liste des changements (finalisation du TP1)

Ce fichier liste toutes les modifications faites pour couvrir l'énoncé du TP1 (INF37407).
Chaque section indique la partie de l'énoncé concernée.

---

## 1. Corrections de bogues dans le code existant

| Fichier | Problème | Correction |
|---|---|---|
| `Travelapp/serializers.py` | Champ `"descriptn"` (faute de frappe) dans `ActiviteSerializer` : toute requête sur les activités plantait | Remplacé par `"description"` |
| `Travel/settings.py` | `SIMMPLE_JWT` (faute de frappe) : la durée du jeton n'était jamais appliquée | Renommé `SIMPLE_JWT` |
| `Travel/settings.py` | L'app `Accounts` n'était pas dans `INSTALLED_APPS` | Ajoutée |
| `Travel/settings.py` | `psycopg` et `dotenv` déclarés comme applications Django (ce n'en sont pas) | Retirés de `INSTALLED_APPS` |
| `Travel/settings.py` | `SecurityMiddleware` déclaré deux fois | Doublon supprimé, `CorsMiddleware` placé avant `CommonMiddleware` |
| `Travelapp/serializers.py` + `views.py` | `voyage` était en lecture seule dans `ParticipantVoyageSerializer`, alors que `perform_create` lisait `validated_data["voyage"]` : `KeyError` (erreur 500) à chaque ajout de participant | `voyage` est maintenant modifiable, et la validation vérifie le propriétaire et les doublons |
| `Travelapp/views.py` | Un éditeur ne pouvait pas créer de destination ou d'activité (seul le propriétaire le pouvait), contrairement à la règle de `permissions.py` | Création permise au propriétaire et à l'éditeur |
| `Travelapp/views.py` | En modification, on pouvait déplacer une destination ou une activité vers le voyage d'un autre utilisateur (Broken Access Control) | Ajout de `perform_update` qui vérifie le voyage cible |
| `Travelapp/serializers.py` | Les validations de dates ne fonctionnaient pas en `PATCH`, car les champs absents de la requête étaient ignorés | Validation basée sur `clean()` du modèle, appliquée à l'instance fusionnée |
| `requirements.txt` | Fichier encodé en UTF-16 : `pip install -r` échoue sur un autre poste | Régénéré en UTF-8 avec toutes les dépendances |
| `.gitignore` | Seul `.env` était ignoré | Ajout de `venv/`, `__pycache__/`, `*.pyc`, etc. |

---

## 2. Modélisation et persistance (§3.2) — `Travelapp/models.py`

- Les règles métier sont maintenant dans `clean()` sur chaque modèle, et sont réutilisées par DRF, GraphQL et l'admin :
  - `Voyage` : `date_fin >= date_debut`. Si on raccourcit un voyage, ses destinations doivent rester dans les nouvelles dates.
  - `Destination` : `date_depart >= date_arrivee`, dates comprises dans celles du voyage, et les activités doivent rester dans les dates de la destination.
  - `Activite` : `cout >= 0`, date comprise dans celles de la destination.
  - `ParticipantVoyage` : le propriétaire ne peut pas être ajouté comme participant.
- Contraintes d'intégrité au niveau PostgreSQL (`CheckConstraint`) :
  `voyage_fin_apres_debut`, `destination_depart_apres_arrivee`, `activite_cout_positif`
  (en plus de `participant_unique_par_voyage`, qui existait déjà).
- Nouveaux champs `Voyage.date_creation` et `Voyage.date_modification`.
- Nouvelle catégorie d'activité : `culture`.
- `Meta.ordering` défini sur chaque modèle, pour avoir un ordre stable.
- **Nouvelle migration** : `Travelapp/migrations/0002_contraintes_dates_et_horodatage.py` (déjà appliquée sur la base locale).

---

## 3. Gestion des voyages, filtrage et tri (§3.3, §3.10)

### Nouveau fichier `Travelapp/filters.py` (django-filter)
- **Voyages** : `statut`, `titre`, `pays`, `debut_apres`, `debut_avant`, `fin_apres`, `fin_avant`, `proprietaire_moi`
- **Destinations** : `voyage`, `ville`, `pays`, `arrivee_apres`, `depart_avant`
- **Activités** : `destination`, `voyage`, `categorie`, `nom`, `cout_min`, `cout_max`, `date_apres`, `date_avant`
- **Participants** : `voyage`, `role`, `utilisateur`

### `Travelapp/views.py`
- Recherche (`?search=`) et tri (`?ordering=-date_debut`, `?ordering=cout_total`, etc.) sur chaque ressource.
- Pagination (20 éléments par page).
- Utilisation de l'ORM : `select_related`, `prefetch_related`, `annotate` (`Count`, `Sum`, `Coalesce`), `aggregate`, `values().annotate()` (GROUP BY), filtres `Q`, sous-requêtes `pk__in`.
  - La sous-requête évite que la jointure sur les participants ne multiplie les lignes et ne fausse les sommes.
- Champs calculés : `nb_destinations` et `cout_total` (voyages), `nb_activites` et `cout_activites` (destinations).
- `GET /api/voyages/{id}/` renvoie le détail complet : destinations, puis leurs activités, et les participants (`VoyageDetailSerializer`).
- **Nouvelle action** `GET /api/voyages/{id}/budget/` : coût total, coût par catégorie et coût par destination.

---

## 4. Destinations, activités, participants (§3.4, §3.5)

- `DestinationDetailSerializer` : une destination avec ses activités, ce qui illustre la relation inverse `destination.activites`.
- `ParticipantVoyageSerializer` : vérifie les doublons et le propriétaire, et empêche de changer le voyage ou l'utilisateur après la création.
- La relation plusieurs-à-plusieurs `Voyage.participants` passe par `ParticipantVoyage`, qui stocke le rôle et la date d'adhésion.

---

## 5. API externe Open-Meteo, REST (§3.6) — `Extern/open_meteo.py`

- `geocoder(ville, pays=None)` :
  - demande 10 résultats et choisit celui du bon pays (comparaison sans accents ni majuscules) ;
  - par exemple, « Paris, France » plutôt que « Paris, Texas » ;
  - renvoie aussi la région, le fuseau horaire et la population.
- `meteo(lat, lon)` :
  - renvoie la météo actuelle et 7 jours de prévisions (min/max, précipitations, vent) ;
  - traduit les codes WMO en français (ex. « Neige modérée ») ;
  - ne garde que les champs utiles.
- Gestion des erreurs :
  - `DestinationIntrouvable` (ville inconnue ou vide) ;
  - `AucuneDonnee` (réponse sans données) ;
  - `ServiceExterneError` (délai dépassé, erreur HTTP, réseau, JSON invalide) ;
  - délai maximal de 5 s par appel.

## 6. API externe Countries, GraphQL (§3.7) — nouveau fichier `Extern/countries.py`

- Requête GraphQL avec une variable `$code`, qui ne sélectionne que les champs utiles : nom, nom local, capitale, continent, monnaie, langues et drapeau.
- Gère les erreurs GraphQL renvoyées avec un code HTTP 200 (`"errors": [...]`), les pannes réseau et les pays introuvables (`PaysIntrouvable`).
- Le code ISO du pays provient du géocodage Open-Meteo : c'est ce qui rend les deux sources complémentaires.

## 7. Agrégation des données (§3.8) — nouveau fichier `Extern/services.py`

- `agreger_destination(destination)` combine :
  1. les données PostgreSQL (destination, voyage, activités, coût, nombre de nuits) ;
  2. le géocodage Open-Meteo (REST) ;
  3. la météo Open-Meteo (REST), à partir des coordonnées obtenues en 2 ;
  4. les informations sur le pays (Countries GraphQL), à partir du code ISO obtenu en 2.
- Dégradation gracieuse : si un service échoue, sa section vaut `null`, la raison est indiquée dans `erreurs`, et le reste de la fiche est quand même renvoyé.
- Cache mémoire de 15 minutes sur les appels externes.
- Accessible par :
  - REST : `GET /api/destinations/{id}/details/` ;
  - GraphQL : requête `detailsDestination(id: ...)`.
- Nouveaux points d'accès de test (`Extern/views.py`, `Extern/urls.py`) :
  - `GET /api/externe/meteo/?ville=Rimouski&pays=Canada` : 400 si `ville` manque, 404 si la ville est introuvable, 503 si le service est en panne ;
  - `GET /api/externe/pays/CA/`.

---

## 8. Interface d'administration (§3.9)

### `Travelapp/admin.py`
- **Voyage** :
  - inlines Destinations et Participants ;
  - colonnes calculées « Destinations » et « Participants » ;
  - `list_editable` sur le statut ;
  - `date_hierarchy` ;
  - recherche par ville de destination.
- **Destination** : inline Activités et colonne « Coût des activités ».
- **Activité** : filtre par pays de destination et `date_hierarchy`.
- `autocomplete_fields`, `list_select_related` et titres de l'admin en français.

### `Accounts/admin.py`
- La fiche Utilisateur affiche ses participations aux voyages (inline).

---

## 9. API REST (§3.10) et documentation Swagger

### Fichier `Travel/urls.py`
| URL | Rôle |
|---|---|
| `/swagger/` | Documentation interactive Swagger (drf-yasg), avec bouton **Authorize** pour le jeton `Bearer` |
| `/redoc/` | Documentation ReDoc |
| `/swagger.json` | Schéma OpenAPI (utilisable pour l'import dans Postman) |
| `/graphql/` | API GraphQL et interface GraphiQL |
| `/api/externe/...` | Services externes |

### Liste complète des points d'accès REST
```
POST   /api/auth/authentification/     inscription (publique)
POST   /api/auth/login/                obtenir access + refresh (JWT)
POST   /api/auth/token/refresh/        renouveler le jeton d'accès
GET    /api/auth/moi/                  profil de l'utilisateur connecté          (nouveau)
GET|POST          /api/voyages/
GET|PUT|PATCH|DEL /api/voyages/{id}/
POST   /api/voyages/complet/           voyage + destinations + activités (transaction)  (nouveau)
GET    /api/voyages/{id}/budget/       agrégats de coûts                         (nouveau)
GET|POST          /api/destinations/
GET|PUT|PATCH|DEL /api/destinations/{id}/
GET    /api/destinations/{id}/details/ agrégation PostgreSQL + REST + GraphQL    (nouveau)
GET|POST          /api/activites/
GET|PUT|PATCH|DEL /api/activites/{id}/
GET|POST          /api/participants/
GET|PUT|PATCH|DEL /api/participants/{id}/
GET    /api/externe/meteo/?ville=&pays=                                          (nouveau)
GET    /api/externe/pays/{code}/                                                 (nouveau)
```
Codes de statut utilisés : 200, 201, 204, 400, 401, 403, 404 et 503.

---

## 10. API GraphQL interne (§3.11) — nouveaux fichiers

### `Travelapp/schema.py`
- **Types** : `UtilisateurType`, `VoyageType`, `DestinationType`, `ActiviteType`, `ParticipantVoyageType`.
  - `UtilisateurType` n'expose ni le mot de passe, ni l'e-mail, ni les droits d'administration.
  - Champs calculés : `coutTotal`, `monRole`, `coutActivites`.
- **Requêtes avec arguments** :
  - `moi` ;
  - `voyages(statut, titre, pays, ordre)` ;
  - `voyage(id)` ;
  - `destinations(voyageId, pays)` ;
  - `destination(id)` ;
  - `activites(destinationId, categorie, coutMax, ordre)` ;
  - `detailsDestination(id)`.
- **Mutations** :
  - `creerVoyage`, `modifierVoyage`, `supprimerVoyage` ;
  - `creerDestination`, `modifierDestination`, `supprimerDestination` ;
  - `creerActivite`, `modifierActivite`, `supprimerActivite` ;
  - `ajouterParticipant`, `retirerParticipant`.
- Mêmes règles d'accès que l'API REST :
  - les types filtrent aussi leurs relations (`get_queryset`) ;
  - une ressource d'un autre utilisateur apparaît comme « introuvable ».
- Validation par `full_clean()`, ce qui applique les mêmes règles que le REST.

### `Travel/schema.py`
- Schéma racine (`Query` et `Mutation`).

### `Travel/graphql_view.py`
- Vue GraphQL qui accepte le **même JWT** que l'API REST (`Authorization: Bearer ...`).
- Sans JWT, elle utilise la session Django, avec la protection CSRF conservée.

---

## 11. Validation, transactions et intégrité (§3.12)

- Validation à trois niveaux :
  1. **base de données** : `CheckConstraint` et `UniqueConstraint` ;
  2. **modèle** : `clean()` ;
  3. **API** : serializers DRF (`ValidationModeleMixin` réutilise `clean()`, et `validate_cout`).
- **Transaction** : `VoyageCompletSerializer.create()`, appelé par `POST /api/voyages/complet/`, crée le voyage, ses destinations et leurs activités dans un seul `transaction.atomic()`.
  - Si un seul élément est invalide (par exemple une activité hors des dates), **rien** n'est enregistré : c'est un rollback.
  - Ce comportement est vérifié par le test `test_rollback_si_un_element_est_invalide`.

Exemple de corps pour `POST /api/voyages/complet/` :
```json
{
  "titre": "Italie", "date_debut": "2027-09-01", "date_fin": "2027-09-10",
  "destinations": [
    {"ville": "Rome", "pays": "Italie", "date_arrivee": "2027-09-01", "date_depart": "2027-09-05",
     "activites": [{"nom": "Colisée", "categorie": "culture", "date": "2027-09-02", "cout": "25"}]}
  ]
}
```

---

## 12. Authentification et sécurité (§3.13)

### `Travel/settings.py`
- `DEFAULT_PERMISSION_CLASSES = IsAuthenticated` : tout est protégé par défaut.
  - Seule l'inscription est ouverte, avec `AllowAny` explicite.
- JWT :
  - jeton d'accès valide 1 h, jeton de rafraîchissement valide 1 jour ;
  - la session est gardée en plus pour l'API navigable et l'admin.
- Limitation de débit (throttling) : 30 req/min pour un anonyme, 300 req/min pour un utilisateur connecté.
- `SECRET_KEY` obligatoire : l'application refuse de démarrer si elle est absente.
- `ALLOWED_HOSTS` et `CORS_ALLOWED_ORIGINS` sont lus depuis `.env`.
- Hors `DEBUG` : cookies `Secure`, `nosniff` et `X_FRAME_OPTIONS=DENY`.
- Langue `fr-ca`, fuseau `America/Toronto`.

### `Travelapp/permissions.py`
- Fonctions partagées par REST et GraphQL : `voyages_accessibles`, `peut_lire`, `peut_modifier`, `peut_ajouter_contenu`.

| Rôle | Voyage | Destinations / activités | Participants |
|---|---|---|---|
| Propriétaire | lecture + écriture + suppression | lecture + écriture | gestion |
| Éditeur | lecture | lecture + écriture | lecture |
| Lecteur | lecture | lecture | lecture |
| Non-membre | **404** (ressource invisible) | 404 | 404 |

### Autres fichiers
- `.env.example` : modèle de configuration sans secrets réels.
- `Accounts/views.py` : nouveau point d'accès `GET /api/auth/moi/`.

---

## 13. Tests (§3.14) — 54 tests, tous réussis

| Fichier | Contenu |
|---|---|
| `Travelapp/tests.py` | Authentification (401), CRUD, détail imbriqué, filtres et tri, budget, validations (dates, coût, statut, doublons, contrainte PostgreSQL), permissions (non-membre 404, lecteur 403, éditeur, propriétaire, déplacement interdit), transaction et rollback, agrégation avec services simulés et dégradation, GraphQL (requêtes, mutations, validation, permissions, mot de passe non exposé) |
| `Extern/tests.py` | Open-Meteo : choix du bon pays, introuvable, panne réseau, délai dépassé, HTTP 500, transformation des données. Countries : réponse, pays introuvable, erreur GraphQL. Vues 400, 404 et 503 |
| `Accounts/tests.py` | Inscription : succès, mots de passe différents, mot de passe faible. Profil `moi` |

Les appels externes sont simulés (`unittest.mock`) : les tests ne dépendent pas d'Internet.

---

## 14. Dépendances ajoutées (`requirements.txt`)

- `drf-yasg` : Swagger / OpenAPI
- `graphene-django` : API GraphQL et GraphiQL
- `django-filter` : filtrage
- `setuptools`

---

## Commandes utiles

```bash
# Installation sur un autre poste
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # puis remplir les valeurs
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver

# Tests
#   Option A : PostgreSQL (une fois, dans pgAdmin) : ALTER USER <utilisateur> CREATEDB;
python manage.py test
#   Option B : sans droit CREATEDB, les tests tournent sur SQLite
#   (PowerShell) $env:TESTS_SQLITE="True"; python manage.py test
#   (bash)       TESTS_SQLITE=True python manage.py test
```

### Exemple GraphiQL (`http://127.0.0.1:8000/graphql/`)
Dans l'onglet **Headers** : `{"Authorization": "Bearer <access>"}`
```graphql
query {
  voyages(statut: "planifie", ordre: "-date_debut") {
    titre monRole coutTotal
    destinations { ville pays activites { nom categorie cout } }
  }
}

mutation {
  creerVoyage(titre: "Maroc", dateDebut: "2027-10-01", dateFin: "2027-10-08") {
    voyage { id titre statut }
  }
}
```

---

## À faire de votre côté

1. **Changer la `SECRET_KEY` du `.env`**.
   - Elle ne fait que 7 caractères et PyJWT affiche un avertissement : il faut au moins 32 octets pour signer les JWT.
   - Pour en générer une : `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
2. **Retirer les fichiers `.pyc` déjà suivis par Git**. Ils l'étaient avant la mise à jour du `.gitignore`, qui ne les retire pas de l'index :
   `git rm -r --cached Accounts/__pycache__ Extern/__pycache__ Travel/__pycache__ Travelapp/__pycache__ Travelapp/migrations/__pycache__`
3. **Faire le commit** de l'ensemble des changements.
4. **Préparer la collection Postman**. Le plus simple est d'importer `http://127.0.0.1:8000/swagger.json`.
5. **Rédiger le rapport LaTeX et enregistrer la vidéo OBS**.
