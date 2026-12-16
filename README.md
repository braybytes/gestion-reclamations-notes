# Gestion des réclamations de notes (cycle Licence)

Application Django permettant aux étudiants de consulter leurs notes et de déposer une réclamation pendant une période ouverte, et aux administrateurs de traiter ces réclamations, gérer les comptes, les notes et les imports CSV.

- Documentation fonctionnelle et technique : [docs/PROJECT.md](docs/PROJECT.md)
- Charte graphique « Sable » et interdits : [docs/DESIGN.md](docs/DESIGN.md)

## Prérequis

- Python 3.12
- (Production) Docker et Docker Compose

## Installation (développement)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
python manage.py migrate
python manage.py createcachetable
python manage.py runserver
```

Sans `DATABASE_URL`, la base SQLite `db.sqlite3` est utilisée. La feuille de style compilée `static/css/tailwind.css` est versionnée ; après modification des templates ou de `assets/tailwind/input.css`, la régénérer :

```powershell
python manage.py tailwind build
```

Les fichiers `locales/*.json` ne sont pas surveillés par le rechargement automatique : redémarrer `runserver` après les avoir modifiés.

## Données de démonstration

```powershell
python manage.py seed_demo --reset
```

Commande réservée au développement (`DEBUG=True`). `--reset` vide entièrement la base avant de la remplir.

Elle crée :
- l'année courante, avec une période de réclamation ouverte aujourd'hui ;
- les filières INF et GC, avec des matières sur les 6 semestres ;
- un administrateur (`admin@example.test`), 20 étudiants et leurs notes ;
- des réclamations dans tous les états.

Les identifiants sont affichés dans la console. Le mot de passe commun est la valeur `DEV_SEED_PASSWORD` du fichier `.env`.

## Tests et qualité

```powershell
python -m pytest
```

```powershell
ruff check .
```

```powershell
ruff format --check .
```

La suite comprend un audit automatique de la charte (`core/tests/test_audit.py`) :
- parité fr/en et aucun texte en dur ;
- ni emoji, ni dégradé, ni ombre, ni rayon > 4 px, ni ressource externe ;
- contrastes WCAG AA des deux thèmes.

Le test de décisions concurrentes avec verrous réels ne s'exécute que sur PostgreSQL (`DATABASE_URL=postgres://…`).

## Imports CSV

Menu **Imports** (administration). Chaque import propose un modèle téléchargeable : UTF-8 avec BOM, séparateur `;`, une ligne d'exemple.

| Import | Colonnes | Remarques |
|---|---|---|
| Matières | `program_code;cursus_semester;number;title` | filière existante, semestre 1-6, numéro 1-6 |
| Étudiants | `matricule;last_name;first_name;program_code;level` | crée les comptes ; fichier des mots de passe initiaux téléchargeable **une seule fois**, pendant 10 minutes, depuis la même session |
| Notes | `matricule;subject_code;value` | année choisie dans le formulaire ; code matière au format `INF 345` ; note existante refusée sauf si « mettre à jour les notes existantes » est coché |

Règles communes :
- séparateur `;` ou `,` détecté automatiquement ; décimales à virgule ou à point ;
- 2 Mo et 5000 lignes au maximum ;
- le fichier est entièrement validé avant toute écriture ; l'aperçu liste les erreurs (ligne, colonne, message) ;
- l'écriture, après confirmation, est atomique (tout ou rien) et journalisée.

## Déploiement (Docker)

1. Copier `.env.example` en `.env` et renseigner au minimum :
   - `DEBUG=False`
   - `SECRET_KEY` (50 caractères aléatoires ou plus)
   - `ALLOWED_HOSTS=mon-domaine.example,localhost` (`localhost` sert au contrôle de santé du conteneur)
   - `CSRF_TRUSTED_ORIGINS=https://mon-domaine.example`
   - `POSTGRES_PASSWORD`
2. Construire et démarrer :

```powershell
docker compose up -d --build
```

3. Créer le premier administrateur, au choix :
   - renseigner `ADMIN_EMAIL` et `ADMIN_PASSWORD` dans `.env` : le compte est créé au démarrage s'il n'existe pas (son mot de passe n'est jamais écrasé ensuite) ;
   - ou en interactif :

```powershell
docker compose exec web python manage.py createsuperuser
```

Le conteneur `web` :
- applique les migrations et crée la table de cache au démarrage ;
- sert l'application avec gunicorn sur le port 8000, et les fichiers statiques avec WhiteNoise (noms hachés, compression).

Les pièces jointes sont stockées dans le volume `private_media`. Elles ne sont jamais exposées par une URL publique.

À placer derrière un reverse proxy HTTPS qui transmet `X-Forwarded-Proto`. Les réglages de production activent :
- les cookies `Secure` ;
- la redirection HTTPS ;
- HSTS (1 an) ;
- `nosniff` et `X-Frame-Options: DENY`.

Le contrôle de santé (`/healthz`) vérifie la connexion à la base.

## Déploiement sur Render

Le fichier `render.yaml` décrit le service web (Docker) et la base PostgreSQL gérée.

1. Sur Render : **New → Blueprint**, choisir ce dépôt GitHub.
2. Render demande `ADMIN_EMAIL` et `ADMIN_PASSWORD` : ce sera le premier administrateur, créé au démarrage. `SECRET_KEY` est générée automatiquement et `DATABASE_URL` est reliée à la base.
3. Une fois le site en ligne et le premier mot de passe changé, `ADMIN_PASSWORD` peut être supprimée des variables d'environnement.

Le nom d'hôte `*.onrender.com` est accepté automatiquement. Pour un domaine personnalisé, l'ajouter dans `ALLOWED_HOSTS` et `CSRF_TRUSTED_ORIGINS` (`https://…`).

Limites de l'offre gratuite :
- le disque est éphémère : les pièces jointes des réclamations sont perdues à chaque déploiement ou redémarrage. Il faut un disque persistant (offre payante, section `disk` de `render.yaml`) ;
- le service se met en veille après une période d'inactivité ; le premier accès suivant est lent ;
- la base PostgreSQL gratuite a une durée de vie limitée : consulter les conditions de Render.

## Déploiement sur Railway

Railway construit le `Dockerfile` (réglages dans `railway.toml`) et fournit `PORT`.

1. **New Project → Deploy from GitHub repo**, choisir ce dépôt.
2. Dans le projet : **+ Create → Database → PostgreSQL**.
3. Dans le service web, onglet **Variables**, ajouter :
   - `DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (référence vers la base) ;
   - `SECRET_KEY` = une clé aléatoire (`python -c "import secrets; print(secrets.token_urlsafe(64))"`) ;
   - `DEBUG` = `False`, `I18N_STRICT` = `False` ;
   - `ADMIN_EMAIL` et `ADMIN_PASSWORD` : premier administrateur, créé au démarrage (supprimer `ADMIN_PASSWORD` ensuite) ;
   - optionnel : `GUNICORN_WORKERS` = `2`, `SECURE_HSTS_SECONDS` = `3600`.
4. Onglet **Settings → Networking → Generate Domain** : le domaine `*.up.railway.app` est accepté automatiquement (`RAILWAY_PUBLIC_DOMAIN`), ainsi que l'hôte des contrôles de santé.
5. Pièces jointes : ajouter un **Volume** monté sur `/app/private_media`, sinon elles sont perdues à chaque déploiement. Le conteneur tourne avec un utilisateur non root : si l'envoi d'une pièce jointe échoue faute de droits d'écriture, ajouter la variable `RAILWAY_RUN_UID` = `0`.
