# Registre des décisions d'architecture

Format court : contexte → décision → conséquences. Une décision n'est modifiée qu'en session
interactive ; on ajoute alors une nouvelle entrée qui remplace l'ancienne.

---

## D-001 — Registres d'extension pour respecter le DAG (2026-12-14)

**Contexte.** Certaines fonctions de la spec placées dans une app de bas niveau doivent connaître
des apps de niveau supérieur : recherche unifiée (`lore/services/search.py`), export Markdown
(`lore/services/export_markdown.py`), panneaux de la fiche d'entité (épingles, mini-frise, mots
`conlang`), vue « où est utilisé » d'un `Document`.

**Décision.** L'app de bas niveau définit un **registre** dans son `services/` ; les apps de niveau
supérieur s'y inscrivent dans `AppConfig.ready()`. Registres prévus :

| Registre | Module | Inscrits |
|---|---|---|
| Panneaux de fiche | `lore/services/entity_panels.py` | `timeline`, `cartography`, `conlang` |
| Fournisseurs de recherche | `lore/services/search.py` | `lore` (entités, documents), `timeline`, `cartography`, `conlang` |
| Exporteurs Markdown | `lore/services/export_markdown.py` | `lore`, `timeline`, `conlang` |
| Usages d'un document | `documents/services/usage.py` | `lore`, `timeline`, `cartography`, `conlang` |

**Conséquences.** Les 6 apps et les chemins de la spec sont conservés ; aucun import ne remonte le
graphe. Chaque fournisseur applique lui-même les règles de visibilité (mode Lecteur). Le mécanisme
est implémenté au ticket 040 (panneaux), puis réutilisé.

## D-002 — Placement de la visibilité et de `CanonStatus` (2026-12-14)

**Décision.**
- `accounts/services/visibility.py` décide du **mode de consultation** de la requête (Auteur,
  Lecteur, Aperçu Lecteur) et expose un booléen `is_reader_view`.
- `CanonStatus` (`TextChoices`) est défini une seule fois dans `lore` et importé par `timeline`,
  `cartography`, `conlang`.
- `lore/services/visibility.py` fournit les filtres de querysets réutilisables (`CANON` seulement,
  `author_notes` masquées).

## D-003 — Tailwind CSS v4 via `django-tailwind` + Node.js (2026-12-14)

**Décision.** `django-tailwind` en mode Tailwind v4, app `theme` générée par
`manage.py tailwind init`. Node.js est requis sur la machine de développement.

**Conséquences.**
- `theme` est une app de présentation sans modèles, hors du graphe métier (n'importe rien).
- Le CSS compilé (`theme/static/css/dist/`) et `node_modules/` sont ignorés par git ; le build de
  production se fait dans une étape Node du `Dockerfile` (ticket 091).
- En mode autonome, l'agent ne compile pas le CSS (pas de `node_modules` dans le worktree) ; les
  tests ne dépendent jamais du CSS compilé. La revue visuelle se fait localement avec
  `manage.py tailwind dev` (ou `start`) après fusion.
- htmx, Leaflet et ses plugins sont copiés dans `static/vendor/` en session interactive (pas de
  CDN, pas de téléchargement en autonome).

## D-004 — État local des tickets hors git (2026-12-14)

**Décision.** `tasks/{queue,drafts,done,failed,logs}/` et `.claude/worktrees/` sont ignorés par git ;
seul `tasks/TEMPLATE.md` est suivi. L'historique fonctionnel est porté par `docs/ROADMAP.md` (cases
cochées dans chaque commit de ticket).

## D-005 — Qualité : ruff (2026-12-14)

**Décision.** `ruff check` et `ruff format` font partie de la définition de « terminé » ;
`Bash(poetry run ruff *)` est autorisé dans `scripts/run_queue.py`.

## D-006 — Tests transverses à la racine (2026-12-14)

**Décision.** `tests/test_architecture.py` vérifie le DAG des imports (analyse `ast`), l'absence de
`GenericForeignKey`/`ContentType` et de champ `document_type`. Les tests d'intégration qui touchent
plusieurs apps vivent dans `tests/integration/`, jamais dans `<app>/tests/`.

## D-007 — Tuilage synchrone (2026-12-14)

**Décision.** Pas de Celery. Le tuilage est lancé par la commande `rebuild_map_tiles` et par une
action d'administration, avec `tile_status` / `tile_error`. À réévaluer si les scans dépassent ce
qu'une requête supporte.

## D-008 — Toujours la dernière version stable de Django (2026-12-14)

**Contexte.** `SPEC.md` §2 indique Python 3.12+ et Django 5.x. On préfère suivre la dernière version
stable pour rester couvert par les correctifs de sécurité.

**Décision.** Remplace `SPEC.md` §2 sur ce point.
- Django : dernière version stable, contrainte Poetry `^6.1` (6.1.4 au 2026-12-14). Les versions
  6.x suivantes arrivent avec `poetry update`.
- Python : **3.13+**, car `django-unfold` (0.112) exige Python ≥ 3.13.
- Le passage à une version majeure (7.0) est un ticket interactif dédié : on relève la contrainte,
  on vérifie la compatibilité de `django-unfold` et `django-tailwind`, puis on lance la suite complète.

**Conséquences.** Une version non-LTS n'a de correctifs de sécurité que quelques mois après la
sortie de la suivante : il faut suivre chaque version de fonctionnalités (environ tous les 8 mois)
et lancer `poetry update` régulièrement.

## D-009 — Environnement d'exécution et dépendances du socle (2026-12-14)

**Contexte.** Ticket 000. La machine de développement a Python 3.14 (pas de 3.13) ; on veut un
environnement de développement aussi proche que possible de la production.

**Décision.**
- **Python 3.14** est la version de référence : venv local (`poetry env use python3.14`) et image
  Docker du ticket 091. `requires-python = ">=3.13,<4.0"` (la borne haute est imposée par
  `django-unfold`, sinon Poetry refuse la résolution).
- Contraintes : bornes `>=x,<majeure suivante`, sauf `django-unfold` et `ruff`, **verrouillés sur la
  mineure** (`<0.113`, `<0.18`) car ils changent de comportement entre mineures ; les monter est
  un choix explicite.
- `gunicorn` et `whitenoise` sont installés dès le socle (les tickets autonomes ne peuvent pas
  ajouter de dépendance). Le middleware WhiteNoise est actif dans **tous** les environnements ;
  `whitenoise.runserver_nostatic` en dev. Le stockage `CompressedManifestStaticFilesStorage` est
  défini dans `base`/`prod` ; `dev` et `test` utilisent le stockage simple (pas de `collectstatic`).
- Modules de réglages par défaut : `manage.py` → `dev`, pytest → `test`, `wsgi`/`asgi` → `prod`
  (toujours surchargeables par `DJANGO_SETTINGS_MODULE`). Pas de `python-dotenv` : `.env` n'est lu
  que par docker-compose ; `prod` refuse de démarrer sans `DJANGO_SECRET_KEY` et
  `DJANGO_ALLOWED_HOSTS`.
- SQLite : en plus de WAL, `foreign_keys` et `transaction_mode = IMMEDIATE`, on ajoute
  `PRAGMA synchronous=NORMAL` (réglage recommandé avec WAL) et `timeout = 20` s d'attente sur verrou.
  Le tout est centralisé dans `config.settings.base.sqlite_database()`.

## D-010 — Garde-fous automatiques dans pytest (2026-12-14)

**Contexte.** La barrière de qualité de `scripts/run_queue.py` ne lance que `pytest`.

**Décision.**
- `tests/test_migrations.py` exécute `makemigrations --check` : une migration oubliée fait échouer
  pytest.
- `tests/test_architecture.py` contient la table `APP_DEPENDENCIES`, vérifiée **identique** au
  tableau de `CLAUDE.md` (modifier l'un impose de modifier l'autre). L'analyse `ast` couvre les
  imports à toute profondeur, les imports relatifs, `import_module` / `__import__` et les chaînes
  `"app.Model"` passées à `get_model`, `ForeignKey`, `OneToOneField`, `ManyToManyField` (migrations
  comprises). Un dossier racine avec `apps.py` absent de la table fait échouer le test.
- Les migrations générées sont exclues de ruff (`extend-exclude`), pour qu'un `makemigrations` ne
  casse jamais `ruff format --check`.
- La fixture autouse `_isolated_media_root` redirige `MEDIA_ROOT` vers `tmp_path` dans tous les tests.

## D-011 — Fondations front : vendor, thème, CSP (2026-12-14)

**Contexte.** Ticket 001.

**Décision.**
- **Fichiers vendor** : copiés depuis le tarball npm officiel après vérification de l'intégrité
  `sha512` publiée par le registre, rangés dans `static/vendor/<lib>/<version>/`, listés avec leur
  SHA-256 dans `static/vendor/VERSIONS.md`. Un test échoue si un fichier manque, diffère ou n'est
  pas déclaré. Mise à jour : uniquement en session interactive.
- Versions : **htmx 2.0.11** (la 4.x n'est qu'en `next`), **Leaflet 1.9.4** (la 2.0 est en bêta ;
  `leaflet-draw` est abandonné, `leaflet-geoman-free` est le candidat pour le ticket 067).
  Leaflet n'est chargé que par les pages qui incluent `includes/leaflet_assets.html` dans le bloc
  `map_assets`.
- **Aucun JavaScript inline** dans les gabarits (testé) : le thème passe par `static/js/theme-init.js`
  (chargé de façon bloquante, sans flash) et `theme-toggle.js` ; le jeton CSRF de htmx passe par
  l'attribut `hx-headers` de `<body>`. Une CSP stricte reste donc possible au ticket 090.
- **Thème** : mode sombre par classe `.dark` sur `<html>` (`@custom-variant dark`), préférence
  système par défaut, choix mémorisé dans `localStorage` (`beacon-theme`). Pile de polices système,
  aucune police téléchargée.
- **Tailwind** : app `theme` écrite à la main d'après le modèle v4 de `django-tailwind` 4.6 (pas de
  `cookiecutter`), sans `postcss-nested` / `postcss-simple-vars` (inutiles en v4). Sources
  explicites (`templates/`, `*/templates/`, `static/js/`, `*/static/*/js/`) avec `source(none)` :
  ni `.venv` ni `node_modules` ne sont scannés. `package-lock.json` est suivi par git.
- `django-browser-reload` : dépendance du groupe **dev**, activé uniquement dans `config/settings/dev.py`.
- **Lien « Admin » provisoire** : affiché si `user.is_staff`, jusqu'à ce que le ticket 010 le
  remplace par le service de visibilité.

## D-012 — Connexion obligatoire sur toute l'application (2026-12-14)

**Contexte.** `SPEC.md` §4.2 décrit les rôles Auteur et Lecteur mais ne dit rien des visiteurs
anonymes. L'univers est privé.

**Décision.**
- **Aucune donnée n'est accessible sans authentification.** `django.contrib.auth.middleware.LoginRequiredMiddleware`
  (Django ≥ 5.1) est actif dans tous les environnements ; seules les vues marquées
  `@login_not_required` y échappent : la page de connexion du site, celle de l'admin, et en dev
  `django-browser-reload`. Les fichiers statiques (WhiteNoise) restent publics ; les **médias**
  ne doivent jamais l'être (à respecter au ticket 090).
- Toute nouvelle vue est protégée par défaut ; l'usage de `@login_not_required` est interdit hors
  des vues ci-dessus, sauf décision consignée ici.
- `accounts/services/visibility.py` traite tout de même un anonyme comme `READER` (mode le plus
  restrictif), par défense en profondeur.
- La connexion/déconnexion minimale arrive donc au ticket 010 (avec le middleware) ; le ticket 011
  garde la finition de l'interface.

**Conséquences.** Chaque ticket qui ajoute une vue teste qu'un anonyme est redirigé vers la page de
connexion. Le test de rendu de `/` pour un anonyme (ticket 001) devient un test de redirection.

## D-013 — Site d'admin personnalisé et pages de connexion de l'admin (2026-12-14)

**Contexte.** Ticket 010. `/admin/` doit refuser les lecteurs, même avec `is_staff=True`. La
configuration par défaut d'Unfold (`unfold.apps.DefaultAppConfig`) remplace `admin.site` par un
`UnfoldAdminSite` dans son `ready()`, ce qui écraserait tout site personnalisé.

**Décision.**
- `INSTALLED_APPS` liste `"unfold.apps.BasicAppConfig"` (et non `"unfold"`), toujours **avant**
  l'admin, puis `"accounts.apps.BeaconAdminConfig"` à la place de `"django.contrib.admin"`.
  `BeaconAdminConfig` (`default_site = "accounts.admin_site.BeaconAdminSite"`) installe
  `BeaconAdminSite(UnfoldAdminSite)`, dont `has_permission` exige en plus `can_access_admin(user)`.
  Les apps s'enregistrent avec un `@admin.register` normal, sans référence au site.
- Dans `accounts/apps.py`, `AdminConfig` est importé via le module (`from django.contrib.admin import
  apps as admin_apps`) : un nom `AdminConfig` nu dans le module ferait voir deux configurations par
  défaut à Django.
- **Deux pages de connexion, comportement de Django accepté.** Pour un anonyme, les vues propres à
  `AdminSite` (`admin:index`, `admin:logout`, `admin:password_change`…) redirigent vers
  `/admin/login/` (attribut `login_url` posé par `admin_view`) ; les vues de modèles
  (`/admin/<app>/<model>/`) passent par `LoginRequiredMiddleware` et redirigent vers `LOGIN_URL`
  (`/accounts/login/`). Les deux pages sont publiques au sens de D-012.
- `tests/test_login_required.py` attend pour chaque route la même cible que le middleware
  (`login_url` de la vue, sinon `LOGIN_URL`) et échoue si une route renvoie vers une autre page que
  ces deux-là.

**Conséquences.** Revenir à `"unfold"` ou à `"django.contrib.admin"` dans `INSTALLED_APPS` réadmet
les lecteurs staff : `accounts/tests/test_admin.py` (`test_admin_uses_beacon_site`,
`test_staff_reader_is_refused`) le détecte. Le test exhaustif ne couvre que les routes nommées sans
argument ; l'étendre aux routes à arguments (valeurs factices par convertisseur, la redirection
ayant lieu avant la vue) est à prévoir quand `lore` ajoutera ses premières pages.

## D-014 — Service des fichiers du coffre et visibilité (2026-12-15)

**Contexte.** D-012 interdit les médias publics. `Document` n'a pas de statut canon et `SPEC.md` ne
dit pas si un lecteur voit le coffre.

**Décision.**
- Les fichiers du coffre ne sont servis que par des vues Django authentifiées, par slug, en
  développement comme en production. `media/` n'est jamais exposé directement.
- Original et miniature sont accessibles à tout utilisateur connecté : les fiches `CANON` les
  affichent aux lecteurs.
- La grille et la page de détail sont réservées au mode Auteur. Un lecteur ou un auteur en « Aperçu
  Lecteur » n'y a pas accès et ne voit jamais `Document.notes`.
- Seules les images PNG, JPEG et WebP s'affichent en ligne ; tout le reste est téléchargé.

**Conséquences.** Risque accepté : un lecteur qui devine un slug peut ouvrir un fichier lié à un
brouillon. Le choix « vue Django ou Caddy » du ticket 090 est tranché pour le coffre ; le service des
tuiles de `cartography` reste à décider (063).

## D-015 — Écriture dans le coffre et suppression des fichiers (2026-12-15)

**Contexte.** `accounts/services/visibility.py` laisse ses droits d'écriture à un auteur en « Aperçu
Lecteur », alors que D-014 lui ferme la grille et le détail. Par ailleurs, Django ne supprime pas du
stockage le fichier d'un objet supprimé ou remplacé.

**Décision.**
- Toutes les pages du coffre suivent le **mode de consultation**, écriture comprise : un lecteur et un
  auteur en « Aperçu Lecteur » reçoivent 403 (`documents/decorators.py::author_mode_required`). La
  règle générale de `visibility.py` (l'écriture dépend du rôle) reste valable ailleurs, `/admin/`
  compris ; chaque app qui s'en écarte le consigne ici.
- L'upload depuis le coffre est limité à **50 Mo** par fichier. L'admin n'est pas limité.
- Quand un document est supprimé ou que son fichier est remplacé, l'original **et** ses miniatures sont
  supprimés du stockage, après validation de la transaction, y compris depuis l'admin et ses actions en
  masse. Un fichier encore référencé par un autre document est conservé.

**Conséquences.** La suppression est définitive : seule une sauvegarde de `media/` permet de revenir en
arrière. Django n'applique la limite de 50 Mo qu'après réception du fichier ; une limite au niveau du
serveur est à prévoir au ticket 090.

## D-016 — Notes d'apparition visibles des lecteurs (2026-12-16)

**Contexte.** `SPEC.md` §6.1 ne dit pas si `WorkAppearance.work_notes_markdown` est privé.

**Décision.** Ce champ est visible des lecteurs : il décrit l'état ou le rôle de la fiche dans une
œuvre. Les remarques privées vont dans `Entity.author_notes`.

**Conséquences.** Seule la visibilité de la fiche compte : les apparitions d'une fiche non `CANON`
restent masquées aux lecteurs. Le rendu passe par le moteur Markdown, comme le reste.

## À trancher plus tard
- **Service des médias en production** (ticket 090) : WhiteNoise ne sert pas `media/`. Options : vue
  Django protégée par authentification, ou conteneur Caddy dans `docker-compose.yml`.
