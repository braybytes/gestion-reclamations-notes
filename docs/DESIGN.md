# Charte graphique « Sable »

## 1. Principes esthétiques

Interface **épurée, éditoriale et aérée**, inspirée de l'édition papier contemporaine :
- Hiérarchie par la typographie, l'espacement et des filets fins de `1px`.
- **Aucune ombre portée (`box-shadow: none`)**.
- **Rayons minimaux** : `2px` sur les champs et boutons, `4px` maximum sur les cartes.
- **Zéro effet gadget** : pas de dégradés, pas d'emojis, pas de pastilles ou badges colorés, pas d'icônes décoratives, pas d'animations de survol, pas de look « template IA ».

## 2. Palette sémantique

Les couleurs sont définies via des variables CSS `--sable-*` sur `:root[data-theme="dark"]` (défaut) et `:root[data-theme="light"]` dans `assets/tailwind/input.css`, puis mappées dans la config Tailwind v4 (`@theme inline`) sur les tokens : `bg`, `surface`, `line`, `ink`, `muted`, `accent`, `accent-ink`, `ok`, `danger`. La palette par défaut de Tailwind est **supprimée** (`--color-*: initial`), de même que les ombres (`--shadow-*: initial`) et les rayons (seuls `rounded-xs`/`rounded-sm` = 2 px et `rounded-md` = 4 px existent) : une classe hors charte ne génère tout simplement rien.

Le thème est lu côté serveur (cookie `theme`) et rendu dans `<html data-theme="…">` dès la première réponse : aucun script, aucun flash.

| Token | Rôle | Sombre (défaut) | Clair |
| :--- | :--- | :--- | :--- |
| `bg` | Fond principal de page | `#151311` | `#F8F6F2` |
| `surface` | Fond de carte, panneau, barre latérale | `#1D1A17` | `#FFFFFF` |
| `line` | Bordures et filets séparateurs (`1px`) | `#2E2924` | `#E6E1D8` |
| `ink` | Texte principal et titres | `#ECE8E2` | `#211D19` |
| `muted` | Texte secondaire, métadonnées, labels discrets | `#968F85` | `#6F675D` |
| `accent` | Action principale, lien actif, repère de focus | `#C49A6C` | `#8A5A2B` |
| `accent-ink` | Texte sur fond `accent` | `#151311` | `#FFFFFF` |
| `ok` | État de succès (filet gauche et texte) | `#6FA287` | `#3F7A5A` |
| `danger` | État d'erreur / action destructive | `#B5766E` | `#9A4F47` |

## 3. Typographie et polices auto-hébergées

Toutes les polices sont servies localement en `.woff2` depuis `static/fonts/` (aucun CDN) :
- **Titres (`font-serif`)** : `Source Serif 4` — hiérarchie éditoriale (`h1`..`h3`).
- **Corps de texte (`font-sans`)** : `Source Sans 3` — taille de base `16px`, interlignage confortable.
- **Identifiants techniques (`font-mono`)** : `IBM Plex Mono` — matricules étudiants, codes matières, notes chiffrées (`tabular-nums`).

## 4. Layout de base

- **En-tête sobre** (`border-b border-line bg-surface`) :
  - Nom de l'application (`{% t "app.name" %}`), lien vers le tableau de bord.
  - Sélecteur de langue `FR / EN` (formulaire `POST` vers `/preferences/language/`).
  - Bascule de thème `Sombre / Clair` (formulaire `POST` vers `/preferences/theme/`).
  - Ces deux sélecteurs utilisent `.switch-option` : texte en petites capitales, l'option active est soulignée en `accent` et porte `aria-pressed="true"` (pas de fond, pas de pastille).
  - Menu utilisateur minimal en `<details>` natif (identifiant en `font-mono`, rôle en texte discret, lien changement de mot de passe, bouton déconnexion `POST`).
- **Conteneur principal** : largeur maximale `72rem` (`max-w-[72rem] mx-auto`).
- **Navigation par rôle** :
  - **Admin (`admin`)** : navigation latérale `w-56` (`templates/layouts/admin_sidebar.html`), liens `.nav-link` sur un filet vertical `1px` ; lien courant marqué par un filet `2px` `accent` et `aria-current="page"`. Empilée au-dessus du contenu sous `md`.
  - **Étudiant (`student`)** : navigation horizontale simple sous l'en-tête (`templates/layouts/student_nav.html`), liens `.tab-link`, lien courant souligné `2px` `accent`.
  - Les sections pas encore construites sont rendues en `.nav-link-disabled` / `.tab-link-disabled` (texte atténué, `aria-disabled`).

## 5. Composants de base

Toutes les classes ci-dessous sont définies dans `@layer components` de `assets/tailwind/input.css`. Après modification d'un template ou du CSS : `python manage.py tailwind build`.

### 5.1 Boutons
- Rayon : `rounded-[2px]`, hauteur minimale `40px` (`44px` sur zones tactiles principales), typographie `text-sm font-medium`, zéro ombre, zéro transition de translation/zoom.
- **Primaire (`.btn-primary`)** : `bg-accent text-accent-ink border border-accent`.
- **Secondaire (`.btn-secondary`)** : `bg-transparent text-ink border border-line hover:border-muted`.
- **Destructif (`.btn-danger`)** : `bg-transparent text-danger border border-danger`.
- **Lien-bouton (`.btn-link`)** : bouton sans bordure ni fond, aspect de lien (ex. déconnexion dans le menu).

### 5.2 Champs de formulaire
- Label toujours placé **au-dessus** du champ (`<label for="...">` explicite).
- Conteneur `.field`, label `.field-label`, champ `.field-input` (`bg-bg text-ink border border-line rounded-xs px-3 py-2`), bordure `accent` au focus, contour de focus global `2px accent`.
- Gabarit prêt à l'emploi : `{% include "components/field.html" with field=form.x %}` (label, widget rendu par Django avec `aria-describedby` / `aria-invalid`, aide, erreurs). `I18nFormMixin` pose la classe `field-input` sur tous les widgets ; les champs listés dans `mono_fields` (matricule, codes) sont en `font-mono`. Dates : `core.forms.DateInput` (sélecteur natif).
- Résumé d'erreurs de formulaire : `{% include "components/form_errors.html" %}`.
- Texte d'aide `.field-help` relié par `aria-describedby`.
- Erreur de champ `.field-error`, attribut `aria-invalid="true"` sur le champ.

### 5.3 Tableau
- Classe `.table` sur `<table>` ; cellules numériques `td.num` / `th.num` (alignées à droite, `font-mono tabular-nums`).
- Structure sémantique (`<table>`, `<caption>`, `<thead scope="col">`, `<tbody>`).
- Dense, lisible, **aucun zébrage**.
- En-têtes en `text-xs uppercase tracking-wider text-muted border-b border-line`.
- Lignes séparées par un simple filet `border-b border-line`.
- Valeurs numériques et matricules en `font-mono tabular-nums`.

### 5.4 Carte
- Conteneur éditorial sobre (`.card`) : `bg-surface border border-line rounded-md` (4 px) `p-6`.
- Zéro ombre portée, séparation interne éventuelle par filet `border-t border-line`.

### 5.5 Message d'état
- **Sans fond coloré, sans pastille, sans icône décorative**.
- Simple texte précédé d'un **filet de `2px` à gauche** (`border-l-2 pl-3 py-1 text-sm`) :
  - Succès : `.status-ok`
  - Erreur : `.status-error`
  - Information / avertissement : `.status-info`
- Les messages flash Django passent par `templates/components/messages.html`, qui choisit la classe selon le niveau.

### 5.6 État vide
- Bloc `.empty-state` (bordure `1px`, `rounded-md`, aligné à gauche, sans illustration) :
  - Titre court `.empty-state-title` (serif).
  - Phrase explicative `.empty-state-body`.
  - Lien ou bouton d'action optionnel en `mt-4`.

### 5.7 En-tête de page et listes
- `{% include "components/page_header.html" with title_key=… lead_key=… action_url=… action_key=… %}` : titre serif, phrase d'introduction, action principale à droite, filet bas.
- Actions de ligne : liens texte (`Modifier`, `Supprimer` en `text-danger`), alignés à droite ; les actions qui modifient l'état sont des `<form method="post">` avec `.btn-link`.
- États textuels (ex. période de réclamation « À venir / Ouverte / Fermée ») : petit texte sous la valeur, `text-ok` pour l'état actif, `text-muted` sinon. Jamais de badge.
- Filtres : formulaire GET au-dessus du tableau, boutons « Filtrer » / « Réinitialiser » ; HTMX (`hx-get`, `hx-trigger="change"`, `hx-target`) remplace seulement le tableau.
- Confirmation de suppression : page dédiée, bouton `.btn-danger` + `.btn-secondary` d'annulation.

### 5.8 Identifiants
- `.code` : `font-mono tabular-nums` pour matricules, codes matières, valeurs chiffrées.

### 5.9 Pages d'erreur
- `templates/403.html`, `404.html`, `500.html` : code en `font-mono` atténué, titre serif, phrase, bouton secondaire de retour. Même en-tête que le reste de l'application.

### 5.10 Statuts, historique, notifications
- Statut de réclamation : texte seul coloré (`text-ink` déposée, `text-accent` en cours, `text-ok` acceptée, `text-danger` rejetée). Jamais de pastille.
- Historique (timeline) : liste à filet gauche `border-l`, entrées séparées par des filets fins ; date en petit texte atténué. Aucun point coloré.
- Compteurs de file : texte brut (« Déposée : 3 · En cours d'examen : 2 … »).
- Lien d'en-tête « Notifications (n) » en texte simple, rien si 0 ; non lues en gras dans la liste.

### 5.11 Responsive et accessibilité
- Tableaux enveloppés dans `overflow-x-auto` (défilement horizontal du tableau seul) ; `.table` est `relative` pour que les libellés `sr-only` restent dans la zone de défilement.
- Formulaires et grilles passent en une colonne sous `sm`/`lg`.
- Focus visible : contour 2 px `accent` sur tout élément interactif ; lien d'évitement en tête de page ; `<html lang>` suit la langue active.
- Contrastes AA vérifiés par test sur les deux palettes (texte ≥ 4.5:1, contour de focus ≥ 3:1).

### 5.12 Icônes fonctionnelles
- Icônes admises : sélecteurs de thème et de langue (soleil / lune, globe), cloche du lien « Notifications », et icône de type dans la liste des notifications (boîte de réception déposée, horloge en cours, coche acceptée en `text-ok`, croix rejetée en `text-danger`). SVG inline `currentColor`, trait 1,75, 16 px, dans `templates/components/icons/`, toujours accompagnées d'un texte.
- Bouton `.icon-button` : cible de 32 px, `aria-label` et `title` traduits (« Passer en thème clair », « Passer en anglais »), icône `aria-hidden`.
- Aucune autre icône : les actions restent des libellés texte.

### 5.13 Animations (GSAP)
- GSAP 3 auto-hébergé (`static/vendor/gsap.min.js`), piloté par `static/js/motion.js` ; uniquement `opacity`/`transform`, durées 0,2 à 0,6 s, `power2.out`.
- Entrée de page : navigation puis blocs du contenu en cascade (y 12 px), lignes de tableau en cascade (y 6 px, 40 lignes au plus).
- Contenu remplacé par HTMX (filtres, panneau d'actions) : fondu court du bloc puis des lignes ; messages d'état glissés depuis la gauche.
- Compteur de notifications : petit rebond quand la valeur change ; la cloche sonne au chargement s'il y a des non lues, quand le compteur change, et oscille au survol.
- Page de connexion : deux colonnes ; le panneau de présentation de gauche reste fixe (`lg:sticky`) pendant le défilement de la colonne de droite. Entrée : éléments du panneau depuis la gauche, filet d'accent qui se trace, carte du formulaire puis champs en cascade ; erreur de connexion secouée ; rubriques d'aide révélées au défilement (`IntersectionObserver`).
- Icônes thème/langue : rotation au survol et au clic ; boutons : léger enfoncement à l'appui ; menu utilisateur : déroulé court.
- `prefers-reduced-motion: reduce` : aucune animation (`gsap.matchMedia`), le contenu n'est jamais masqué. Si le script ne charge pas, une animation CSS de secours rend le contenu visible après 2 s.

## 6. Interdits stricts

- Emojis dans l'interface ou la documentation utilisateur.
- Dégradés CSS (`linear-gradient`, `radial-gradient`).
- Ombres portées (`box-shadow`, classes `shadow-*`).
- Badges ou pastilles colorés (`rounded-full`, fonds teintés).
- Coins très arrondis (`> 4px`).
- Icônes décoratives (seules les icônes fonctionnelles du § 5.12 sont admises).
- CDN externes (CSS, JS, polices).
- Textes en dur dans les templates ou le code Python.
- Animations hors de `motion.js`, sur des propriétés de mise en page, ou ignorant `prefers-reduced-motion`.
- `localStorage` ou `sessionStorage` (y compris indirectement : `hx-boost` et `hx-push-url` interdits, cache d'historique HTMX désactivé).
