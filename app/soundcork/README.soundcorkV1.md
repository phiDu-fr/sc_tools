# Module soundcork v1 : documentation

27 décembre 2026

## Objet

Le serveur Soundcork séparé (FastAPI) est remplacé par un module Python intégré à `sc_app`, dans `app/soundcork/`. Il répond aux enceintes Bose SoundTouch sur le port 8000 et utilise les mêmes données, sans conversion. L’interface de l’application reste sur le port 80.

## Modifications

### Nouveau dossier `app/soundcork/`

| Fichier | Rôle |
| --- | --- |
| `__init__.py` | expose `start_soundcork` et `list_devices` |
| `server.py` | routes Flask et démarrage du serveur dans un thread |
| `config.py` | configuration lue dans le `.env` |
| `devices.py` | découverte d’une enceinte inconnue (UPnP, port 8090) |
| `errors.py` | remplace l’exception HTTP de FastAPI |
| `marge.py`, `datastore.py`, `model.py`, `bmx.py`, `utils.py`, `constants.py` | code repris de Soundcork, adapté pour ne plus dépendre de FastAPI |
| `resources/`, `media/`, `swupdate.xml`, `LICENSE` | ressources et licence MIT d’origine |

Deux corrections par rapport à Soundcork : l’ajout d’un élément récent fonctionne quand `Recents.xml` est vide, et un caractère `+` dans une URL Orion n’est plus perdu.

### `app/app.py`

Le serveur est démarré avant les autres imports, car `soundtouch_api` lance une synchronisation dès son chargement.

```python
from soundcork import start_soundcork
start_soundcork(8000)
```

### `app/soundtouch_api.py`

- `parse_device_info()` appelle `list_devices()` au lieu de lire la page HTML `/admin/`.
- Le compte vient de `SC_MARGE_ACCOUNT` (variable `ACCOUNT_ID`).
- La détection des ST10 continue de passer par la route `/full`.

## Configuration

| Variable | Rôle | Valeur par défaut |
| --- | --- | --- |
| `SC_MARGE_ADDR` | adresse du Raspberry connue des enceintes | `127.0.0.1` |
| `SC_MARGE_PORT` | port inscrit dans les URL renvoyées | `8000` |
| `SC_MARGE_ACCOUNT` | numéro de compte Marge | aucune, obligatoire |
| `SOUNDCORK_DATA_DIR` | dossier des données dans le conteneur | `/data` |

Le port d’écoute est fixé par `start_soundcork(8000)` dans `app.py`. `SC_MARGE_PORT` doit avoir la même valeur. L’adresse du Raspberry doit rester fixe (réservation DHCP).

Données utilisées, sous `/data/<compte>/` : `Presets.xml`, `Recents.xml`, `Sources.xml` et `devices/<enceinte>/DeviceInfo.xml`. `Sources.xml` peut contenir des identifiants : ne pas le partager.

## Routes servies

| Famille | Chemins | Usage |
| --- | --- | --- |
| Démarrage et connexion | `/marge/streaming/support/power_on`, `sourceproviders`, `account/login`, `device/<id>/streaming_token` | contact des enceintes |
| Compte | `/marge/streaming/account/<compte>/full`, `devices`, `sources`, `provider_settings` | lecture du compte |
| Presets et récents | `…/device/<id>/presets`, `preset/<n>`, `recents`, `recent`, `…/presets/all` | lecture et écriture |
| Enceintes et sources | `…/device/`, `…/device/<id>`, `…/source`, `…/source/<id>` | ajout, renommage, suppression |
| Groupes stéréo | `…/group`, `…/group/<id>`, `…/device/<id>/group` | paires ST10 |
| Services radio | `/bmx/registry/v1/services`, `/core02/svc-bmx-adapter-orion/prod/orion` et `orion/station` | registre et flux Orion |
| Divers | `/media/`, `/updates/soundtouch`, `/v1/scmudc/`, `/v1/stapp/`, `api_versions.xml`, mises à jour logicielles, éligibilité aux services | compatibilité |
 
Radio Browser est interrogé directement par les enceintes ; le module fournit seulement son entrée dans le registre.

## Hors périmètre

- Spotify, TuneIn et SiriusXM (des icônes peuvent apparaître, sans que le service fonctionne).
- Les interfaces `/admin` et `/miniapp`, les routes `/mgmt`, `/service`, `/scan`, `/add_device`.
- La préparation d’une nouvelle enceinte se fait avec les scripts (`rootST.sh`, `create_data.sh`).
- `/marge/streaming/efe/environments` non gérée

## Installation et mise à jour

1. Sauvegarder `/home/pi/soundcork/data`.
2. Copier le dossier `app/soundcork/`, `app.py` et `soundtouch_api.py`.
3. Arrêter l’ancien conteneur Soundcork pour libérer le port 8000.
4. Reconstruire et relancer `sc_app`. Pour une modification ultérieure du code : `docker compose restart sc_app`.

## Vérification et dépannage

```bash
curl -i http://192.168.1.116:8000/bmx/registry/v1/services
docker compose logs -f sc_app | grep -E '" (400|404|500) |preset|recent|orion|group|Traceback'
```

| Symptôme | Explication ou action |
| --- | --- |
| `GET /marge` en `404` | sans conséquence |
| `power_on` en `400` | enceinte inconnue : vérifier son `DeviceInfo.xml` |
| `Route non gérée` | route absente du module : noter la ligne |
| `No route to host` ou `Connection refused` (websocket) | enceinte éteinte, en redémarrage ou adresse IP changée |
| `Traceback` | afficher la suite avec `grep -A25 Traceback` |

## Retour arrière

Arrêter `sc_app`, relancer l’ancien conteneur Soundcork, puis restaurer la sauvegarde de `data` seulement si les données sont abîmées. Pour relancer `sc_app` à côté de l’ancien serveur, remettre aussi les anciens `app.py` et `soundtouch_api.py`.

## Validation

- Comparaison avec Soundcork sur des données fictives : 26 requêtes identiques, 2 différentes à cause de la correction des récents. Toutes les routes n’ont pas été comparées, notamment les suppressions, l’ajout de source ou d’enceinte et la modification de groupe.
- Sur les enceintes réelles, les journaux montrent le démarrage, l’enregistrement d’un preset, les écoutes récentes et les flux Orion en `200`.
- Le 27 décembre 2026, l’utilisateur a confirmé que tout fonctionne.
