# Roadmap — ProjectBeacon

Découpage de `SPEC.md` en tickets atomiques, ordonnés selon le graphe de dépendances
(`accounts` → `documents` → `lore` → `timeline` / `cartography` / `conlang` → transverse → déploiement).

- Chaque ticket produit un livrable testé par `poetry run pytest` et relisible en 5 à 10 minutes.
- Fichier de ticket : `tasks/queue/NNN-app-slug.md` (modèle : `tasks/TEMPLATE.md`).
- **I** = session interactive · **A** = autonome (`scripts/run_queue.py`).
- Cocher la case dans le commit du ticket. Les décisions sont consignées dans `docs/DECISIONS.md`.

## État actuel

- Dernier ticket terminé : **033 — Œuvres `lore`** (`Work` conforme à §6.1, « œuvre » / « œuvres », ordre `title`, slug via `_unique_slug` repli `oeuvre`, choix `WorkMedium` (défaut `VIDEO_GAME`) et `WorkStatus` (défaut `IN_PROGRESS`), `cover_document` en `SET_NULL` (`cover_for_works`), sans statut canon ; `WorkAppearance` (« apparition » / « apparitions ») : `work` / `entity` en `CASCADE` (`appearances` / `work_appearances`), `role_label`, `work_notes_markdown` (visible des lecteurs, D-016, `help_text` le signale) ; `UniqueConstraint` `lore_workappearance_unique_work_entity` (message français) ; migration `0004_work_workappearance` sans donnée ; admin : `WorkAdmin` (recherche sur le titre, filtres support / état) avec l'inline `WorkEntityAppearanceInline`, inline `EntityWorkAppearanceInline` sur `EntityAdmin` après les relations, toutes deux `extra = 0`, `select_related("work", "entity")`, autocomplétion, doublon → message de la contrainte ; pas d'admin dédiée à `WorkAppearance` ; `lore/services/works.py` : `entities_in_work(queryset, work, *, reader_view)` (sous-requête sur les apparitions, sans doublon, `work=None` = tout l'univers, puis `visible_entities`) ; `work_appearances(entity, *, reader_view)` (une requête, ordre titre d'œuvre puis `pk`, `work` et `work__cover_document` préchargés ; lecteur : fiche non `CANON` → `[]`, `defer("work__cover_document__notes")` + `FETCH_RAISE`, `appearance.entity` lève `FieldFetchBlocked`) ; `WorkFactory`, `WorkAppearanceFactory`)
- Ticket précédent : **032 — Relations typées `lore`** (`EntityRelation` conforme à §6.1, « relation » / « relations » : `source` / `target` en `CASCADE` (`outgoing_relations` / `incoming_relations`), `relation_type` en `PROTECT`, `note` ; `UniqueConstraint` `lore_entityrelation_unique_source_type_target` (message français) ; `clean()` refuse `source == target` sur le champ `target`, sans erreur si les deux sont vides ; migration `0003_entityrelation` sans donnée ; admin : inline `OutgoingRelationInline` (`TabularInline` Unfold, `fk_name="source"`, autocomplétion de `target`) sur `EntityAdmin`, `EntityRelationAdmin` (recherche sur le nom des deux fiches, filtre par type) pour les relations entrantes ; `lore/services/relations.py` : `grouped_relations(entity, *, reader_view)` → `RelationGroup(label, relation_type, direction, entries)` (`Direction` `OUTGOING` / `INCOMING` / `SYMMETRIC`, `RelatedEntry(entity, note)`), deux requêtes au plus, fiches liées chargées par `visible_entities`, paire symétrique fusionnée avec la note sortante ; `hierarchy_breadcrumb(entity, *, reader_view)` (racine → parent direct, plus petit `pk` de relation parmi les parents visibles, arrêt sur parent masqué, cycle ou `MAX_DEPTH = 20`) ; fiche de départ non `CANON` en mode lecteur → listes vides ; `EntityRelationFactory`)
- Avant-dernier : **031 — Modèle `Entity` de `lore`** (`Entity` conforme à §6.1, « fiche » / « fiches », ordre `name` puis `pk`, slug via `_unique_slug` repli `fiche` ; `clean()` : `None` → `[]` pour `aliases` et `custom_attributes`, alias (liste de textes, nettoyés des espaces, ni vides, ni doublons ou égaux au nom sans tenir compte de la casse), attributs `[{"key": str non vide, "value": str}]` sans autre clé ; migration `0002_entity` sans donnée ; `EntityAdmin` (`created_by` en lecture seule, rempli à la création, `filter_horizontal` `tags` / `documents`, filtres catégorie / statut / étiquettes) ; `lore/services/visibility.py` : `visible_entities(queryset, *, reader_view)` (lecteur : `CANON` seul, `select_related("category", "cover_document", "created_by")`, `defer("author_notes")`, `fetch_mode(FETCH_RAISE)` → lire les notes lève `FieldFetchBlocked`), `entity_queryset_for(request)`, `visible_author_notes(entity, *, reader_view)` ; limites (`.values()`, `.defer(None)`, filtres sur les notes, relations inverses) dans la docstring du module ; `EntityFactory`)
- Prochain ticket : **034 — Modèles de fiches `lore`** (autonome)

---

## Phase 0 — Socle

- [x] **000** `core-bootstrap` — **I** — git init sur `main`, Poetry (`package-mode = false`, venv dans le projet), Python 3.13+, Django dernière version stable (6.1), `config/settings/{base,dev,test,prod}`, SQLite WAL + clés étrangères, Unfold, `accounts.User` (`AbstractUser` + `role`) dès la migration `0001`, pytest-django, factory-boy, ruff, **toutes les dépendances Python**, `conftest.py`, `tests/test_architecture.py`.
- [x] **001** `theme-frontend-foundation` — **I** — `django-tailwind` (Tailwind v4, app `theme`), `templates/base.html`, thème clair/sombre, htmx et Leaflet dans `static/vendor/`, barre de navigation en français (liens provisoires), squelette du menu latéral Unfold, tests de rendu basiques.

## Phase 1 — `accounts`

- [x] **010** `accounts-visibility` — **A** — connexion obligatoire partout (`LoginRequiredMiddleware`, D-012) avec connexion/déconnexion minimales, `accounts/services/visibility.py` (Auteur / Lecteur / Aperçu Lecteur), bascule en session, context processor, mixins/décorateurs `author_required`, Lecteur exclu de `/admin/`.
- [x] **011** `accounts-auth-ui` — **A** — finition de l'interface de connexion/déconnexion (mise en page Tailwind, messages), menu utilisateur et bouton « Aperçu Lecteur » dans la barre, `UserAdmin` Unfold avec `role`.

## Phase 2 — `documents`

- [x] **020** `documents-models` — **A** — `DocumentTag`, `Document`, `document_upload_path`, slug unique, `file_size_bytes` et `mime_type` automatiques, `is_image`, validation des extensions.
- [x] **021** `documents-zip-admin` — **A** — `services/exports.py::build_documents_zip` (collisions de noms), admin Unfold, action « Télécharger l'archive ZIP ».
- [x] **022** `documents-thumbnails` — **A** — `services/thumbnails.py` (Pillow, cache régénérable, SVG exclu).
- [x] **023** `documents-files` — **A** — service authentifié de l'original et de la miniature par slug (`documents:file`, `documents:thumbnail`, D-014), suppression de la route `MEDIA_URL`.
- [x] **024** `documents-vault-read` — **A** — `/documents/` en grille (mode Auteur), filtre par tags, recherche, page de détail.
- [x] **025** `documents-vault-upload` — **A** — upload rapide (mode Auteur, D-015) sous `/documents/new/upload/`. Les routes fixes ont **deux segments** : `/documents/<slug>/` est une route attrape-tout déclarée en dernier.
- [x] **026** `documents-vault-zip-cleanup` — **A** — sélection multiple → ZIP (`/documents/selection/zip/`), suppression de l'original et des miniatures (`delete_thumbnails`) à la suppression ou au remplacement d'un fichier (D-015).

## Phase 3 — `lore`

- [x] **030** `lore-taxonomies` — **A** — `CanonStatus`, `EntityCategory`, `EntityTag`, `RelationType` + admin.
- [x] **031** `lore-entity-model` — **A** — `Entity` + admin, `lore/services/visibility.py`, validation des alias.
- [x] **032** `lore-relations` — **A** — `EntityRelation` (`clean()`, contrainte d'unicité), regroupement direct/inverse, fil d'Ariane hiérarchique.
- [x] **033** `lore-works` — **A** — `Work`, `WorkAppearance`, filtrage par œuvre.
- [ ] **034** `lore-templates` — **A** — `EntityTemplate`, `build_initial_data_from_template`, test d'indépendance fiche/template.
- [ ] **035** `lore-markdown-core` — **A** — moteur Markdown (tableaux, citations, notes de bas de page), table des matières, nettoyage nh3, tests XSS.
- [ ] **036** `lore-markdown-wikilinks` — **A** — résolution `[[…]]` / `[[…|…]]` par slug, nom et alias (insensible à la casse), lien rouge en mode Auteur, texte brut en mode Lecteur.
- [ ] **037** `lore-markdown-documents` — **A** — `![[doc:…]]` : `<figure>` pour les images, carte de téléchargement sinon.
- [ ] **038** `lore-wikilink-index` — **A** — modèle `WikiLink`, `sync_wikilinks` idempotent, `reconcile_unresolved_wikilinks`, services `create_entity` / `update_entity`, admin en lecture seule.
- [ ] **040** `lore-entity-page` — **I** — `/lore/<slug>/` en 3 zones, infoboîte, relations, apparitions, rétroliens, notes d'auteur repliables, **registre des panneaux** (D-001). Référence de design pour les pages suivantes.
- [ ] **041** `lore-encyclopedia-list` — **A** — `/lore/` avec filtres HTMX (catégorie, tag, statut, œuvre), pagination.
- [ ] **042** `lore-entity-form` — **A** — création/édition, `?template=`, préremplissage `?name=`, réservé aux auteurs.
- [ ] **043** `lore-editor-preview` — **A** — prévisualisation HTMX côte à côte.
- [ ] **044** `lore-editor-autocomplete` — **A** — auto-complétion `[[` (endpoint + script).
- [ ] **045** `lore-editor-documents` — **A** — fenêtre modale d'insertion de document + upload en ligne (via `documents/services`).
- [ ] **046** `lore-editor-infobox` — **A** — édition des attributs clé/valeur.
- [ ] **047** `lore-editor-relations` — **A** — édition en ligne des relations typées et des apparitions par œuvre.
- [ ] **048** `lore-works-pages` — **A** — `/works/`, page œuvre, sélecteur de périmètre global (en session).

## Phase 4 — `timeline`

- [ ] **050** `timeline-models` — **A** — `Era`, `TimelineEvent`, tri avec index négatifs et décimaux, admin.
- [ ] **051** `timeline-services` — **A** — filtres (ère, œuvre, entité, importance, statut), visibilité, `suggest_sort_order`.
- [ ] **052** `timeline-explorer` — **A** — `/timeline/`, frise verticale par ère, filtres HTMX.
- [ ] **053** `timeline-event-pages` — **A** — page de détail + formulaire avec index suggéré.
- [ ] **054** `timeline-entity-panel` — **A** — mini-frise sur la fiche d'entité (registre des panneaux).

## Phase 5 — `cartography`

- [ ] **060** `cartography-map-models` — **A** — `WorldMap`, `MapLayer` + admin.
- [ ] **061** `cartography-pin-zone-models` — **A** — `MapPin`, `MapZone`, toutes les validations `clean()`.
- [ ] **062** `cartography-tiling` — **A** — `generate_map_tiles` (pyramide 256 px, remplacement atomique, WebP avec repli PNG), testé sur image en mémoire.
- [ ] **063** `cartography-tiling-ops` — **A** — commande `rebuild_map_tiles`, action d'admin « Régénérer les tuiles », URL de service des tuiles.
- [ ] **064** `cartography-read-api` — **A** — `compute_map_distance`, filtres ère/calque/œuvre/auteur, endpoints JSON en lecture.
- [ ] **065** `cartography-viewer` — **I** — `/maps/` et `/maps/<slug>/` : Leaflet `CRS.Simple`, conversion des coordonnées normalisées, calques, aperçu d'épingle, sous-cartes.
- [ ] **066** `cartography-write-api` — **A** — endpoints JSON réservés aux auteurs, protégés CSRF (épingles, zones).
- [ ] **067** `cartography-editor` — **I** — mode Édition : pose, glisser-déposer, tracé de polygones et routes (plugin de dessin dans `static/vendor/`).
- [ ] **068** `cartography-tools` — **A** — mesure de distance, filtre par ère, filtre par œuvre, recherche d'épingle.
- [ ] **069** `cartography-entity-panel` — **A** — épingles sur la fiche d'entité + test de conservation des positions au remplacement de `source_document`.

## Phase 6 — `conlang`

- [ ] **070** `conlang-language-models` — **A** — `Language`, `PartOfSpeech` + admin.
- [ ] **071** `conlang-lexicon-model` — **A** — `LexiconEntry`, `derived_from`, contrainte d'unicité, admin.
- [ ] **072** `conlang-services` — **A** — recherche bilingue, arbre étymologique protégé contre les cycles, `forge_compound_word`.
- [ ] **073** `conlang-language-pages` — **A** — `/conlang/` et onglets de langue.
- [ ] **074** `conlang-dictionary-ui` — **A** — dictionnaire avec recherche HTMX, arbre étymologique.
- [ ] **075** `conlang-name-forge` — **A** — outil de forge de noms composés.
- [ ] **076** `conlang-entity-panel` — **A** — mots et langues parlées sur la fiche d'entité.

## Phase 7 — Transverse

- [ ] **080** `search-service` — **A** — `lore/services/search.py` + fournisseurs inscrits par chaque app, filtres œuvre/statut/catégorie, mode Lecteur.
- [ ] **081** `search-palette` — **A** — palette `Ctrl+K` en HTMX, résultats groupés par type.
- [ ] **082** `dashboard` — **A** — `/` : dernières fiches, liens rouges les plus cités, statistiques.
- [ ] **083** `export-entities` — **A** — `build_universe_markdown_zip` pour les entités (frontmatter YAML).
- [ ] **084** `export-extensions` — **A** — export chronologie, langues et médias via les exporteurs inscrits, filtres œuvre / canon.
- [ ] **085** `admin-final` — **A** — action « Exporter l'univers en Markdown (.zip) », menu latéral Unfold définitif.
- [ ] **086** `documents-usage` — **A** — vue « où est utilisé » d'un document (registre des usages).
- [ ] **087** `reader-mode-audit` — **A** — `tests/integration/` : aucune fuite de contenu non canon ou de notes d'auteur, sur toutes les pages.

## Phase 8 — Déploiement

- [ ] **090** `prod-settings` — **A** — réglages de production, Gunicorn, WhiteNoise, service des médias (voir `docs/DECISIONS.md`), en-têtes de sécurité.
- [ ] **091** `docker` — **I** — `Dockerfile` (étape Node pour Tailwind), `docker-compose.yml`, volumes séparés (base, `media/documents/`, `media/cartography/tiles/`).
- [ ] **092** `backup` — **A** — commande `backup_universe` (API `sqlite3.backup`) + archive de `media/` + `scripts/backup.sh`.
