# Projet : Gestion des réclamations de notes (Cycle Licence)

## 1. Contexte et périmètre fonctionnel

Application web académique destinée à la gestion des réclamations de notes des étudiants en **cycle licence** :
- **Cursus** : 3 niveaux, 6 semestres (`S1` à `S6`).
- **Notation** : notes sur **20**.
- **Rôles** :
  - **Admin (`admin`)** : configure l'année scolaire, les semestres et leurs périodes de réclamation, les filières, les matières, les comptes utilisateurs et les notes ; instruit et traite les réclamations.
  - **Étudiant (`student`)** : consulte ses notes et soumet des réclamations uniquement pendant la période de réclamation ouverte pour le semestre concerné.

## 2. Stack technique

- **Langage & Framework** : Python 3.12, Django 5 (`5.2.x`).
- **Base de données** : PostgreSQL en production (`DATABASE_URL`), SQLite autorisé en développement via variable d'environnement.
- **Rendu & Interactivité** : Templates Django côté serveur + HTMX (auto-hébergé dans `static/`) + Tailwind CSS compilé localement via `django-tailwind-cli` (aucun CDN, aucune SPA, aucun Django REST Framework).
- **Configuration & Qualité** : `django-environ` (`.env`), settings séparés (`config/settings/base.py`, `dev.py`, `prod.py`), `pytest-django`, `ruff`.

## 3. Architecture des applications Django

| Application | Responsabilité | Statut |
| :--- | :--- | :--- |
| `core` | Utilitaires transverses : i18n JSON (`core/i18n.py` : `t`, `t_lazy`, `format_number`, `format_date`), tag `{% t %}` (builtin, `core/templatetags/i18n_json.py`), middleware langue/thème, préférences (`core/preferences.py`), `I18nFormMixin`, tableaux de bord par rôle, pages d'erreur 403/404/500. | Socle implémenté |
| `accounts` | Modèle utilisateur personnalisé (`identifier`, `role`, `is_active`, `must_change_password`, `language`), authentification par session, changement de mot de passe obligatoire (`ForcePasswordChangeMiddleware`), contrôle de rôle réutilisable (`accounts.mixins.RoleRequiredMixin`, `accounts.decorators.role_required`), commande `seed_dev_users`. | Socle implémenté |
| `academics` | Années scolaires et leurs deux semestres (`AcademicYear`, `Term`), filières (`Program`), matières (`Subject`), services de fenêtre de réclamation (`academics/services.py`), écrans admin sous `/administration/academics/`. | Implémenté (étape 2) |
| `grades` | Saisie, import et consultation des notes sur 20. | Vide (étapes suivantes) |
| `claims` | Dépôt, suivi et traitement des réclamations. | Vide (étapes suivantes) |
| `notifications` | Notifications internes in-app (aucun envoi d'email). | Vide (étapes suivantes) |

## 4. Conventions strictes du projet

1. **Langue du code** : tout le code Python, les modèles, champs, routes internes, variables et tests sont rédigés en **anglais**.
2. **Fuseau horaire** : `Africa/Douala` (`USE_TZ = True`).
3. **Aucun email** : l'application n'envoie jamais d'email (`EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"`).
4. **Authentification et sécurité** :
   - Sessions Django uniquement (aucun JWT).
   - Cookie de session : `HttpOnly`, `SameSite=Lax`, `Secure` piloté par variable d'environnement (`True` en production).
   - Protection CSRF active sur toutes les mutations (formulaires + requêtes HTMX via en-tête `X-CSRFToken`).
   - Interdiction stricte d'utiliser `localStorage` ou `sessionStorage` dans tout le projet (aucune donnée d'authentification ni préférence côté client).
5. **Internationalisation (FR / EN)** :
   - Dictionnaires JSON dans `locales/fr.json` et `locales/en.json` avec clés hiérarchiques.
   - Helper Python `t(key, **params)` et tag template `{% t "key" %}`.
   - Zéro texte en dur dans les templates ou le code Python (messages d'erreur, validations et messages flash inclus).
   - En développement (`DEBUG=True`), toute clé manquante lève une exception ; en production, repli sur le français.
   - Persistance du choix : champ `User.language` pour les utilisateurs connectés, cookie `lang` pour les visiteurs.
   - Formatage des dates et des nombres selon la langue (virgule décimale en français, point en anglais).
6. **Thème (« Sable »)** :
   - Sombre par défaut (`dark`), clair en option (`light`).
   - Cookie `theme` lu côté serveur pour injecter `data-theme` sur `<html>` dès la première réponse HTML (zéro flash).

## 5. Démarrage

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py seed_dev_users      # admin@example.test / 21L0042, mot de passe DEV_SEED_PASSWORD
.venv\Scripts\python manage.py tailwind build      # ou `tailwind runserver` pour le mode watch
.venv\Scripts\python manage.py runserver
.venv\Scripts\python -m pytest
.venv\Scripts\ruff check . ; .venv\Scripts\ruff format --check .
```

- Source Tailwind : `assets/tailwind/input.css` (hors `static/` pour que `collectstatic` ne l'embarque pas). Sortie compilée : `static/css/tailwind.css` (versionnée, l'app démarre sans télécharger le binaire). Binaire Tailwind v4 standalone épinglé (`TAILWIND_CLI_VERSION`, défaut `4.3.5`) téléchargé une fois dans `.django_tailwind_cli/` (ignoré par git).
- Admin Django technique : `/django-admin/` (les écrans d'administration métier viendront sous `/administration/`).

## 6. Choix techniques du socle

- **i18n** : l'i18n gettext de Django n'est pas utilisée pour l'interface. La langue active vit dans une `ContextVar` posée par `LocaleThemeMiddleware` ; `t_lazy` sert aux libellés évalués au rendu (champs de formulaire, `choices` des modèles, admin). `I18N_STRICT` (True en dev et en tests, False en prod) décide entre exception et repli sur le français. Les formats (séparateur décimal, espace fine insécable des milliers, mois, gabarits de date) sont eux aussi dans les JSON, sous `format.*`.
- **Messages de Django** : `I18nFormMixin` remplace les messages `required` / `invalid` / `max_length` ; les erreurs des validateurs de mot de passe sont converties par code (`password_too_short`, etc.) vers les clés `auth.password_change.*`.
- **Préférences** : cookies `lang` et `theme` HttpOnly, SameSite=Lax, Secure aligné sur `SESSION_COOKIE_SECURE`, 1 an. Changement via formulaires POST classiques (fonctionne sans JavaScript), redirection vers `next` validé (`url_has_allowed_host_and_scheme`). Connecté, le champ `User.language` prime sur le cookie ; à la connexion, le cookie est resynchronisé sur le profil.
- **HTMX** : chargé depuis `static/vendor/htmx.min.js` (2.0.11), jeton CSRF transmis par `hx-headers` sur `<body>`. Le cache d'historique HTMX (qui écrit dans le stockage navigateur) est désactivé par `<meta name="htmx-config">` ; ne pas utiliser `hx-boost` ni `hx-push-url`.
- **Erreurs** : handlers personnalisés `core.views.permission_denied/page_not_found/server_error` ; ils re-résolvent la langue car ils peuvent s'exécuter hors du middleware. Le 500 retombe sur un rendu sans contexte si le rendu normal échoue.
- **Garde-fou** : un test échoue si `localStorage`/`sessionStorage` apparaît dans le code du projet (templates, assets, apps, config).

## 7. Structure académique (étape 2)

### Modèles (`academics/models.py`)
- **AcademicYear** : `label` unique au format `AAAA-AAAA` (années consécutives), `start_date`, `end_date`, `is_current`. Une seule année courante : contrainte unique conditionnelle en base + service `set_current_year()` transactionnel. `is_current` n'est pas dans le formulaire : il ne change que par l'action « Définir comme courante ».
- **Term** : `academic_year` (CASCADE, `related_name="terms"`), `rank` 1 ou 2, `start_date`, `end_date`, `claim_start`, `claim_end`. Unique `(academic_year, rank)`. Contraintes en base et `clean()` : fin > début, `claim_start <= claim_end`, `claim_start >= start_date`. La clôture des réclamations peut dépasser la fin du semestre.
- Contrôles croisés année/semestres (`validate_year_terms`) : S1 commence dans l'année, S2 finit dans l'année, S2 commence après la fin de S1, la fenêtre S2 commence après la clôture de la fenêtre S1 (les fenêtres d'une même année ne se chevauchent donc jamais).
- **Program** : `code` unique, 2 à 5 majuscules (validateur + contrainte regex en base ; le formulaire met en majuscules), `name`.
- **Subject** : `program` (PROTECT), `level`, `cursus_semester`, `number`, `title`. `level == ceil(cursus_semester / 2)` imposé en base (`2*level-1 <= semestre <= 2*level`) et dans `clean()`. Unique `(program, cursus_semester, number)`. Le formulaire ne demande pas le niveau, il le calcule.
  - `code` (propriété, jamais stockée) : `"{program} {level}{number}{semester}"`, ex. `INF 345` = niveau 3, matière 4, S5.
  - `term_rank` : 1 si le semestre du cursus est impair, 2 sinon.
  - `Subject.from_code("INF 345")` : retourne la matière ou lève `ValidationError` avec un code exploitable (`code_format`, `code_inconsistent`, `code_unknown`) et un message traduit. À réutiliser pour l'import de notes.

### Services (`academics/services.py`)
- `get_current_year()`, `get_term(year, rank)`, `is_claim_window_open(term, now=None)`, `get_open_claim_term(now=None)`, plus `claim_window_status()` (à venir / ouverte / fermée, dérivé de `is_claim_window_open`), `set_current_year()`, `save_year_with_terms()`.
- **Règle** : seules `is_claim_window_open` et `get_open_claim_term` décident si une fenêtre est ouverte. La date du jour est calculée en `Africa/Douala` (constante `CLAIM_TIMEZONE`, indépendante de `TIME_ZONE`) ; `claim_start` est inclus dès 00:00, `claim_end` jusqu'à 23:59:59.

### Interface admin
- `/administration/academics/years/` : liste (période, fenêtres S1/S2 avec état textuel), création/modification de l'année et de ses deux semestres sur une seule page (préfixes `s1-` / `s2-`), suppression (les semestres partent avec l'année), action « Définir comme courante » (POST).
- `/administration/academics/programs/` et `/subjects/` : CRUD. La liste des matières se filtre par filière, niveau et semestre du cursus ; le formulaire GET fonctionne sans JS et HTMX remplace le tableau au changement (partiel `academics/partials/subject_table.html`, sans `hx-push-url`).
- Suppression protégée : `ProtectedError` est intercepté et transformé en message d'erreur clair (`ProtectedDeleteMixin`). Les futures tables de notes devront référencer `Term`/`Subject` en `PROTECT`.
- Le tableau de bord (admin et étudiant) affiche l'année courante et la fenêtre de réclamation ouverte.

## 8. Comptes, notes, réclamations, notifications (étape 3)

### Comptes (`accounts`)
- `Student` : profil 1-1 de `User` (matricule = `User.identifier`, nom, prénom, filière, niveau 1-3).
- `accounts/services.py` : `create_student`, `create_admin`, `reset_password`, `set_active`.
  - Mot de passe initial aléatoire (12 caractères sans ambiguïtés), affiché une seule fois (page `no-store`), jamais stocké en clair ni envoyé, `must_change_password=True`.
  - Hasheur dédié `pbkdf2_sha256_tmp` (moins d'itérations, rehaché au premier login) pour les imports volumineux.
  - Règles admins : pas d'auto-désactivation, au moins un admin actif (verrou `select_for_update`), aucune suppression.
- Connexion insensible à la casse (`identifier__iexact`).

### Notes (`grades`)
- `Grade` (étudiant, matière, année, valeur `Decimal(4,2)`) : contrainte 0-20 et unicité (étudiant, matière, année) en base, historique `django-simple-history`.
- La matière doit correspondre à la filière et au niveau de l'étudiant (vérifié à la création, saisie et import).
- `core.numbers.parse_decimal` / `grades.fields.parse_grade` : virgule ou point, deux décimales au maximum.

### Imports CSV (`core/imports.py`)
- Moteur générique : `BaseImporter` (colonnes techniques stables, `prepare`, `validate_row`, `apply`) + registre `IMPORTERS`.
- Lecture : UTF-8 (BOM accepté), séparateur `;` ou `,` détecté sur l'en-tête, 2 Mo et 5000 lignes au maximum.
- Flux : envoi → validation complète sans écriture → aperçu (lignes valides + erreurs ligne/colonne/message traduit) → confirmation → écriture atomique tout-ou-rien (revalidation dans la transaction) → `ImportLog`.
- Aperçu en attente : cache serveur 10 min, lié à l'utilisateur et à la session.
- Imports : matières, étudiants (identifiants initiaux téléchargeables une seule fois, 10 min, même session), notes (année choisie, option « mettre à jour les notes existantes »).
- Modèles téléchargeables : UTF-8 avec BOM, `;`, une ligne d'exemple.

### Réclamations (`claims`)
- `Claim` (OneToOne `Grade`), `Attachment` (stockage privé `PRIVATE_MEDIA_ROOT`, noms aléatoires, PDF/JPG/PNG vérifiés par extension et signature, 5 × 5 Mo), `StatusHistory` (immuable : `save` sur existant, `delete`, `update` et `delete` de queryset refusés).
- Toutes les règles sont dans `claims/services.py`.
  - `submit_claim` : propriétaire, fenêtre ouverte, bonne année, bon semestre, unicité.
  - `take_in_review` et `decide` : cycle strict, `select_for_update`, réponse ≥ 10 caractères, nouvelle note différente.
- Chaque transition écrit l'historique et émet `claim_submitted` / `claim_status_changed` dans la transaction.
- Contrôle d'accès objet : les requêtes étudiant filtrent par propriétaire (404 sinon) ; pièces jointes servies uniquement par `claims:attachment`.

### Notifications (`notifications`)
- `Notification` : destinataire, type (clé), `params` JSON, `read_at` ; texte rendu à l'affichage dans la langue du lecteur.
- Créées par les récepteurs des signaux de `claims`, donc dans la même transaction (aucune notification si la transition échoue).
- En-tête : « Notifications (n) », rafraîchi par HTMX toutes les 60 s (`/notifications/count/`, 286 hors connexion) et à chaque page, région `aria-live="polite"`.

### Audit automatique (`core/tests/test_audit.py`)
- Parité fr/en (clés et paramètres), clés utilisées existantes, aucun texte en dur (templates, attributs, appels Python).
- Ni emoji, ni dégradé, ni ombre, ni rayon > 4 px, ni ressource externe.
- Contrastes WCAG AA des deux thèmes, focus 2 px accent.

### Commandes
- `python manage.py seed_demo [--reset]` (DEBUG uniquement) : année courante avec fenêtre ouverte aujourd'hui, filières INF et GC (6 semestres), 1 admin, 20 étudiants, notes, réclamations dans tous les états.

## 9. Journal des étapes

- **Étape 1 — Socle (terminée)** : initialisation projet, settings séparés, 6 apps, modèle utilisateur `accounts.User`, authentification session, changement de mot de passe forcé, contrôle d'accès par rôle, i18n JSON FR/EN, thème Sable dark/light sans flash, Tailwind local + HTMX + polices `.woff2` locales, layout et pages 403/404/500, tests pytest.
- **Étape 2 — Structure académique (terminée)** : modèles `AcademicYear`, `Term`, `Program`, `Subject` avec contraintes en base, services de fenêtre de réclamation, écrans admin (années + semestres, filières, matières filtrables en HTMX), suppression protégée, tests des codes, contraintes et bornes de fenêtre.
- **Étape 3 — Comptes, notes, imports, réclamations, notifications, finition (terminée)** : profils étudiants et administrateurs, notes historisées, moteur d'import CSV atomique avec aperçu, réclamations avec pièces jointes privées et historique immuable, notifications in-app traduites à l'affichage, audit automatique de la charte, `seed_demo`, déploiement Docker (gunicorn, WhiteNoise, PostgreSQL), README.
