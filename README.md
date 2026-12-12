# Planning multi-projets

Application web (Flask) pour créer des diagrammes de Gantt : plusieurs projets affichés l'un sous l'autre, des blocs liés les uns aux autres, des branches simultanées, des notes, des couleurs et un zoom.

## Fonctionnalités

- **Plusieurs projets** empilés, chacun avec un titre, une date de début et une couleur (repliable avec ▾).
- **Blocs** avec titre, durée en jours (0 = jalon) et note (📝, visible au survol de la barre).
- **Avancement** : case « terminé » (dans la liste ou dans la fenêtre du bloc) et pourcentage d'avancement. 100 % équivaut à terminé. La barre se remplit selon l'avancement, le bloc terminé est barré et marqué ✓, et chaque projet affiche son avancement global.
- **Enchaînement logique** : un bloc démarre après un ou plusieurs autres, avec des flèches de dépendance.
- **Insertion entre deux blocs** : menu ⋯ → « Insérer après » ou « Insérer avant ».
- **Branches simultanées** : « Créer une branche » (suite en parallèle) ou « Bloc simultané » (même départ).
- **Zoom** : boutons − / +, curseur ou Ctrl + molette. Option « Jours ouvrés » (week-ends exclus).
- **Export PDF** : bouton « Exporter PDF », on coche un ou plusieurs projets. Le PDF (A4 paysage, plusieurs pages si besoin) reprend le Gantt, les cases terminées, l'avancement, les flèches de dépendance et les notes.
- Les dépendances circulaires sont refusées.

## Structure

```
planning_projets/
├── app.py               # serveur Flask + API + calcul du planning
├── pdf_export.py        # génération des PDF (reportlab)
├── static/
│   └── index.html       # interface (Gantt en SVG)
├── requirements.txt     # flask, gunicorn
├── Dockerfile           # fabrication de l'image
├── docker-compose.yml   # exécution et gestion du conteneur
└── .dockerignore
```

## Démarrage rapide avec Docker Compose

Prérequis : Docker avec le plugin Compose (`docker compose version` doit répondre).

```bash
cd planning_projets
docker compose up -d --build
```

Ouvrez ensuite http://127.0.0.1:5000. Un projet de démonstration est créé au premier lancement (bouton « Démo » pour le recharger).

### Commandes utiles

À lancer depuis le dossier contenant `docker-compose.yml`.

| Action | Commande |
|---|---|
| Construire et démarrer (arrière-plan) | `docker compose up -d --build` |
| Voir l'état (et la santé) | `docker compose ps` |
| Suivre les logs | `docker compose logs -f` |
| Redémarrer | `docker compose restart` |
| Arrêter (conteneur conservé) | `docker compose stop` |
| Redémarrer après un arrêt | `docker compose start` |
| Arrêter et supprimer le conteneur | `docker compose down` |
| Ouvrir un shell dans le conteneur | `docker compose exec planning sh` |

> ⚠️ `docker compose down -v` supprime aussi le volume, donc **toutes vos données**. Sans `-v`, elles sont conservées.

### Ce que fait le docker-compose.yml

- **`build: .`** : construit l'image à partir du `Dockerfile`.
- **`ports: "127.0.0.1:5000:5000"`** : le service n'est accessible que depuis la machine locale.
- **`volumes: planning_data:/data`** : volume Docker qui stocke `data.json`. Les projets survivent aux mises à jour et aux recréations du conteneur.
- **`restart: unless-stopped`** : redémarrage automatique après un plantage ou un redémarrage de la machine.
- **`healthcheck`** : teste l'API toutes les 30 s ; `docker compose ps` affiche `healthy` ou `unhealthy`.

### Changer le port ou ouvrir l'accès

Dans `docker-compose.yml`, seule la partie **gauche** du mapping est le port de la machine :

```yaml
ports:
  - "8080:5000"   # accessible sur le réseau, sur http://<ip-machine>:8080
```

L'application n'a **pas d'authentification**. Gardez `127.0.0.1:` devant le port tant que vous n'ajoutez pas de protection (reverse proxy avec authentification, VPN…).

### Mettre à jour après une modification du code

```bash
docker compose up -d --build
```

Le conteneur est recréé avec la nouvelle image ; le volume (et donc vos données) est conservé.

### Sauvegarder et restaurer les données

```bash
# Sauvegarde
docker compose cp planning:/data/data.json ./sauvegarde.json

# Restauration
docker compose cp ./sauvegarde.json planning:/data/data.json
docker compose restart
```

Le fichier `data.json` est un JSON lisible : vous pouvez aussi le versionner ou l'éditer à la main (conteneur arrêté).

### Dépannage

| Problème | Piste |
|---|---|
| `port is already allocated` / port 5000 occupé | Changez la partie gauche du port (`"8080:5000"`). Sur macOS, le port 5000 est parfois pris par AirPlay. |
| Le conteneur est `unhealthy` ou redémarre | `docker compose logs` pour lire l'erreur. |
| Page d'accueil en erreur (le dossier `static` est introuvable) | Vérifiez que `static/index.html` existe avant le `--build`. |
| Les modifications du code ne sont pas prises en compte | Relancez avec `--build`. |
| Les données ont disparu | Vérifiez que `down -v` n'a pas été utilisé ; `docker volume ls` doit lister `planning_data` (préfixé du nom du dossier). |

## Lancement sans Docker

```bash
pip install -r requirements.txt   # flask, gunicorn, reportlab
python app.py
```

Disponible sur http://127.0.0.1:5000. Les données sont dans `data.json`, à côté de `app.py`.

## Configuration

| Variable | Rôle | Défaut |
|---|---|---|
| `DATA_FILE` | Chemin du fichier de données | `data.json` à côté de `app.py` (`/data/data.json` dans Docker) |

## API (résumé)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/data` | Projets et blocs avec dates calculées |
| PUT | `/api/config` | Jours ouvrés (`{"workdays": true}`) |
| POST | `/api/projects` | Créer un projet |
| PATCH / DELETE | `/api/projects/<id>` | Modifier / supprimer un projet |
| POST | `/api/projects/<id>/tasks` | Ajouter un bloc (`mode` : `after`, `before`, `branch`, `parallel`, avec `ref`) |
| PATCH / DELETE | `/api/tasks/<id>` | Modifier (titre, durée, note, dépendances, `done`, `progress`) / supprimer un bloc |
| GET | `/api/export.pdf?ids=a,b` | PDF des projets listés (tous si `ids` est absent) |
| POST | `/api/reset` | Recharger la démo |

## Notes techniques

- Gunicorn tourne avec **un seul worker** (plusieurs threads) : les données sont dans un fichier JSON, plusieurs processus risqueraient de s'écraser mutuellement.
- À la suppression d'un bloc, ses suivants sont rattachés à ses prédécesseurs.
