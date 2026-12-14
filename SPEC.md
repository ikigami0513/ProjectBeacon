# Cahier des Charges Complet — Bible d'Univers & Atelier de Worldbuilding (Django)

## 1. Vision, Objectifs et Philosophie

Créer une application web **auto-hébergée** (serveur Linux / Docker derrière Tailscale), totalement indépendante de tout autre projet personnel, destinée à concevoir, structurer, explorer et pérenniser un **univers créatif global** appelé à nourrir plusieurs œuvres (jeux vidéo, récits, illustrations ou projets futurs).

### Principes fondateurs
1. **L'univers prime sur les œuvres** : tout le lore vit d'abord dans un référentiel central (le *Canon*). Chaque œuvre (*Life Valley* ou tout autre projet) vient ensuite s'y rattacher pour préciser son périmètre et ses spécificités, sans fragmenter la cohérence globale.
2. **Double interface assumée** :
   * Une **interface créative dédiée** (lecture agréable, rédaction Markdown fluide, recherche instantanée, frise chronologique, cartographie interactive, dictionnaire de langues) conçue pour donner envie d'écrire et d'explorer.
   * Une **interface d'administration Django Unfold (`/admin/`)** dédiée à la maintenance, aux taxonomies, aux actions en masse et à la gestion des comptes.
3. **Souveraineté totale et zéro enfermement** : tout le contenu textuel est stocké en Markdown standard. L'outil permet d'exporter à tout moment une archive complète en fichiers Markdown (`.zip`) accompagnée des médias associés. Aucun format propriétaire et aucun couplage à un moteur de jeu particulier.
4. **Coffre documentaire 100 % agnostique** : les images, croquis, cartes sources, schémas et PDF sont gérés par une application `documents` dédiée, sans type de document codé en dur, réutilisable par toutes les autres applications.
5. **Architecture modulaire stricte** : applications Django isolées, graphe de dépendances acyclique, couche `services/` obligatoire et suite de tests automatisés complète, permettant aussi bien le travail interactif que l'exécution autonome via `git worktree`.

---

## 2. Stack Technique, Conventions et Exploitation

* **Backend** : **Python 3.12+**, gestion des dépendances via **Poetry** (`virtualenvs.in-project = true`), **Django 5.x**, **Django Unfold**.
* **Base de données** : **SQLite** en mode **WAL** (`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`), avec script de sauvegarde à chaud (`sqlite3 ... ".backup ..."`) couplé à l'archivage du dossier `media/`.
* **Interface créative** : Templates Django + **Tailwind CSS** + **HTMX** (recherche instantanée, prévisualisation Markdown, auto-complétion de liens, édition rapide) + **Leaflet.js** (mode coordonnées plates `CRS.Simple` pour la cartographie). Aucun framework SPA lourd (pas de React/Vue).
* **Traitement Markdown & Images** :
  * Rendu Markdown côté serveur avec nettoyage HTML strict (`nh3` ou équivalent) pour prévenir toute faille XSS.
  * **Pillow** pour la validation des médias, la génération de miniatures et le découpage automatique des cartes haute définition en pyramides de tuiles.
* **Déploiement** : `Dockerfile` + `docker-compose.yml` (Gunicorn + WhiteNoise, volumes persistants distincts pour la base SQLite, `media/documents/` et le cache régénérable `media/cartography/tiles/`).
* **Conventions strictes** :
  * **Code, noms de modèles, champs, services, URL techniques, docstrings, commentaires et tests strictement en anglais.**
  * **Interface utilisateur (`verbose_name`, libellés, menus, messages, navigation) entièrement en français.**
  * **Précision numérique** : utilisation de `DecimalField` pour les coordonnées normalisées et les index de tri chronologique.
  * **Aucune donnée personnelle ou lore personnel en seed** : saisie manuelle après déploiement ; données fictives générées uniquement dans les tests automatisés.

---

## 3. Architecture Modulaire & Graphe de Dépendances

Le projet Django est découpé en **6 applications** organisées selon un **Graphe Acyclique Dirigé (DAG)** strict (aucun cycle d'import autorisé) :

* **Niveau 0 — `accounts`** : utilisateurs (`AbstractUser`) et gestion des modes de consultation (Auteur vs Lecteur). Ne dépend d'aucune autre app.
* **Niveau 1 — `documents`** : coffre documentaire 100 % agnostique (`Document`, `DocumentTag`, export `.zip`). Dépend uniquement de `accounts`.
* **Niveau 2 — `lore`** : cœur encyclopédique (catégories, tags, templates, fiches d'entités, liens wiki, rétroliens, relations typées, œuvres). Dépend de `accounts` et `documents`.
* **Niveau 3 — Modules créatifs spécialisés** :
  * **`timeline`** : ères et événements chronologiques fictifs. Dépend de `accounts`, `documents` et `lore`.
  * **`cartography`** : cartes tuilées interactives, épingles et zones géographiques. Dépend de `accounts`, `documents`, `lore` et `timeline` (filtrage optionnel des épingles/zones par ère).
  * **`conlang`** : atelier de langues construites, règles linguistiques et lexique étymologique. Dépend de `accounts`, `documents` et `lore`.

### Contrats inter-applications
1. **Aucune écriture directe sur les modèles d'une autre app** : interdit d'appeler `.save()`, `.update()` ou `.delete()` sur un modèle importé d'une autre app.
2. **Services publics obligatoires** : toute logique complexe ou interaction inter-apps passe par `<app>/services/` dans un bloc `transaction.atomic()`.
3. **Aucun `GenericForeignKey` (`ContentType`)** : toutes les liaisons entre modèles utilisent des `ForeignKey` ou `ManyToManyField` explicites afin de garantir l'intégrité référentielle SQLite.

---

## 4. App `accounts` — Utilisateurs et Modes de Lecture

### 4.1 Modèle `User`
* Hérite de `django.contrib.auth.models.AbstractUser` (`AUTH_USER_MODEL = "accounts.User"` dès la première migration).
* `role` (`CharField(max_length=15)`, choices : `AUTHOR` *Auteur*, `READER` *Lecteur*, default=`AUTHOR`).
* `__str__()` : retourne `self.first_name or self.username`.

### 4.2 Règles de visibilité (Mode Auteur vs Mode Lecture propre)
* Un compte `AUTHOR` (ou superuser) voit tout (fiches `CANON`, `DRAFT`, `HYPOTHESIS`, `RETCON`, ainsi que les `author_notes`), peut éditer dans l'interface créative et accède à Django Unfold.
* Un compte `AUTHOR` dispose d'un bouton bascule **« Aperçu Lecteur »** dans la barre supérieure pour relire son propre univers sans spoilers, sans brouillons ni notes d'auteur.
* Un compte `READER` dispose d'un accès strictement en lecture seule à l'interface créative : il ne voit que les contenus marqués `CANON` (fiches, événements, cartes, langues), ne voit jamais les `author_notes` ni les liens rouges vers des brouillons, et n'a pas accès à `/admin/`.

---

## 5. App `documents` — Coffre Documentaire Agnostique

L'application `documents` stocke tout fichier média ou document de référence (illustrations, croquis, scans de cartes papier, schémas, PDF, notes) **sans aucun champ `document_type` codé en dur**.

### 5.1 Modèles (2 tables)

#### `DocumentTag`
Étiquettes libres configurables (ex. *Carte source*, *Concept art*, *Croquis*, *Référence*, *Alphabet*).
* `name` (`CharField(max_length=80)`, unique)
* `slug` (`SlugField(max_length=90)`, unique)

#### `Document`
* `title` (`CharField(max_length=200)`)
* `slug` (`SlugField(max_length=210)`, unique — utilisé pour l'intégration rapide dans le Markdown)
* `file` (`FileField(upload_to=document_upload_path)`, validé via `FileExtensionValidator(allowed_extensions=["pdf", "jpg", "jpeg", "png", "webp", "svg", "md", "txt"])`)
* `tags` (`ManyToManyField(DocumentTag)`, blank=`True`, related_name=`"documents"`)
* `notes` (`TextField`, blank=`True`)
* `file_size_bytes` (`PositiveBigIntegerField`, default=`0` — calculé automatiquement à la sauvegarde)
* `mime_type` (`CharField(max_length=100)`, blank=`True` — détecté automatiquement pour distinguer facilement les images affichables des fichiers téléchargeables)
* `uploaded_by` (`ForeignKey(settings.AUTH_USER_MODEL)`, on_delete=`PROTECT`, related_name=`"uploaded_documents"`)
* `uploaded_at` (`DateTimeField`, auto_now_add=`True`)
* Propriété `is_image` : vrai si l'extension ou le type MIME correspond à une image affichable (`jpg`, `jpeg`, `png`, `webp`, `svg`).
* **Stockage (`document_upload_path`)** : `documents/<YYYY>/<MM>/<uuid8><ext>`.

### 5.2 Services & Intégration
* **`documents/services/exports.py`** : `build_documents_zip(documents_queryset) -> BytesIO` générant une archive `.zip` avec gestion des collisions de noms.
* **Intégration dans le Markdown** : toute fiche ou note Markdown peut intégrer un fichier du coffre via la syntaxe `![[doc:<slug>]]` ou `![[doc:<slug>|Légende personnalisée]]`. Si `is_image` est vrai, le moteur rend une balise `<figure>` responsive avec légende et lightbox ; sinon, une carte de téléchargement propre.
* **Rattachement agnostique** : chaque modèle consommateur (`Entity`, `TimelineEvent`, `WorldMap`, `Language`) déclare sa propre relation vers `documents.Document`.

---

## 6. App `lore` — Encyclopédie, Templates, Liens Wiki et Œuvres

### 6.1 Modèles (9 tables)

#### `EntityCategory`
Catégories configurables d'entités (ex. *Personnage*, *Lieu*, *Faction*, *Espèce*, *Magie & Technologie*, *Artefact*, *Culture*, *Créature*, *Concept*).
* `name` (`CharField(max_length=80)`, unique)
* `slug` (`SlugField(max_length=90)`, unique)
* `icon` (`CharField(max_length=50)`, blank=`True` — nom d'icône UI/carte par défaut)
* `color` (`CharField(max_length=7)`, default=`"#64748b"` — code hexadécimal pour badges et marqueurs)
* `sort_order` (`PositiveIntegerField`, default=`0`)

#### `EntityTag`
Étiquettes libres transversales (ex. *Ancien Monde*, *Politique*, *Religion*, *Secret*).
* `name` (`CharField(max_length=80)`, unique)
* `slug` (`SlugField(max_length=90)`, unique)

#### `EntityTemplate` (Modèles de fiches réutilisables)
Permet de définir des structures types (ex. *Fiche Personnage*, *Fiche Ville*, *Fiche Faction*, *Fiche Artefact*) et d'initialiser de nouvelles pages en un clic.
* `name` (`CharField(max_length=120)`, unique)
* `slug` (`SlugField(max_length=130)`, unique)
* `description` (`CharField(max_length=255)`, blank=`True`)
* `default_category` (`ForeignKey(EntityCategory)`, null=`True`, blank=`True`, on_delete=`SET_NULL`)
* `default_tags` (`ManyToManyField(EntityTag)`, blank=`True`)
* `default_attributes` (`JSONField`, default=`list`, blank=`True` — liste ordonnée d'objets `{"key": "Population", "value": ""}` pré-remplis dans l'infoboîte)
* `body_markdown_skeleton` (`TextField`, blank=`True` — structure Markdown pré-remplie, ex. titres de sections)
* `author_notes_skeleton` (`TextField`, blank=`True`)
* `created_at` (`DateTimeField`, auto_now_add=`True`)
* `updated_at` (`DateTimeField`, auto_now=`True`)
* **Règle d'indépendance absolue** : créer une `Entity` depuis un `EntityTemplate` **copie** les valeurs dans la nouvelle entité (aucune clé étrangère contraignante ne synchronise la fiche si le template est modifié ultérieurement).

#### `Entity` (Fiche de lore universelle)
* `name` (`CharField(max_length=200)`, db_index=`True`)
* `slug` (`SlugField(max_length=210)`, unique)
* `aliases` (`JSONField`, default=`list`, blank=`True` — liste de noms alternatifs, titres ou surnoms utilisés par la recherche et la résolution des liens `[[...]]`)
* `category` (`ForeignKey(EntityCategory)`, on_delete=`PROTECT`, related_name=`"entities"`)
* `tags` (`ManyToManyField(EntityTag)`, blank=`True`, related_name=`"entities"`)
* `canon_status` (`CharField(max_length=15)`, choices : `CANON` *Canon établi*, `DRAFT` *Brouillon*, `HYPOTHESIS` *Hypothèse / Piste*, `RETCON` *Retcon / Obsolète*, default=`DRAFT`)
* `summary` (`TextField`, blank=`True` — résumé court affiché dans les cartes, résultats de recherche et infobulles)
* `body_markdown` (`TextField`, blank=`True` — contenu encyclopédique principal)
* `author_notes` (`TextField`, blank=`True` — notes privées, coulisses, questions ouvertes, masquées en mode Lecteur)
* `custom_attributes` (`JSONField`, default=`list`, blank=`True` — paires clé/valeur libres ordonnées `[{"key": "...", "value": "..."}]` affichées dans l'infoboîte latérale)
* `cover_document` (`ForeignKey("documents.Document")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"cover_for_entities"`)
* `documents` (`ManyToManyField("documents.Document")`, blank=`True`, related_name=`"entities"` — galerie de médias et pièces jointes rattachées à la fiche)
* `created_by` (`ForeignKey(settings.AUTH_USER_MODEL)`, on_delete=`PROTECT`, related_name=`"created_entities"`)
* `created_at` (`DateTimeField`, auto_now_add=`True`)
* `updated_at` (`DateTimeField`, auto_now=`True`)

#### `RelationType` & `EntityRelation` (Graphe de relations typées)
* **`RelationType`** :
  * `name` (`CharField(max_length=100)`, unique — libellé direct, ex. *« Situé dans »*, *« Membre de »*, *« Créé par »*, *« Allié de »*)
  * `inverse_name` (`CharField(max_length=100)` — libellé inverse affiché automatiquement sur la fiche cible, ex. *« Contient »*, *« Compte parmi ses membres »*, *« A créé »*, *« Allié de »*)
  * `is_hierarchical` (`BooleanField`, default=`False` — permet de remonter un fil d'Ariane géographique ou organisationnel)
* **`EntityRelation`** :
  * `source` (`ForeignKey(Entity)`, on_delete=`CASCADE`, related_name=`"outgoing_relations"`)
  * `relation_type` (`ForeignKey(RelationType)`, on_delete=`PROTECT`)
  * `target` (`ForeignKey(Entity)`, on_delete=`CASCADE`, related_name=`"incoming_relations"`)
  * `note` (`CharField(max_length=255)`, blank=`True` — nuance contextuelle, ex. *« Depuis la chute du Premier Empire »*)
  * **Validation `clean()`** : interdit `source == target`. Contrainte `UniqueConstraint(fields=["source", "relation_type", "target"])`.

#### `WikiLink` (Index automatique des liens `[[...]]`, rétroliens et liens rouges)
Table maintenue automatiquement à chaque sauvegarde d'une entité, jamais éditée manuellement.
* `source_entity` (`ForeignKey(Entity)`, on_delete=`CASCADE`, related_name=`"outgoing_wikilinks"`)
* `raw_target` (`CharField(max_length=200)`, db_index=`True` — texte brut entre crochets avant le `|`, ex. `"Cité de Verre"`)
* `target_entity` (`ForeignKey(Entity)`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"incoming_wikilinks"` — renseigné si une fiche correspond par `slug`, `name` ou `aliases`, sinon `None` = **lien rouge**)
* **Réconciliation automatique** : lorsqu'une nouvelle `Entity` est créée (ou qu'un alias est ajouté), un service réconcilie immédiatement tous les `WikiLink(target_entity__isnull=True)` dont `raw_target` correspond désormais à cette entité.

#### `Work` & `WorkAppearance` (Séparation Canon / Œuvres)
* **`Work`** :
  * `title` (`CharField(max_length=150)`, unique — ex. *Life Valley*, *Chroniques des Piliers*)
  * `slug` (`SlugField(max_length=160)`, unique)
  * `medium` (`CharField(max_length=30)`, choices : `VIDEO_GAME` *Jeu vidéo*, `NOVEL` *Roman*, `SHORT_STORY` *Nouvelle*, `COMIC` *BD / Manga*, `TABLETOP` *Jeu de rôle / Plateau*, `OTHER` *Autre*, default=`VIDEO_GAME`)
  * `status` (`CharField(max_length=20)`, choices : `CONCEPT` *Concept*, `IN_PROGRESS` *En cours*, `COMPLETED` *Terminée*, `ARCHIVED` *Archivée*, default=`IN_PROGRESS`)
  * `summary` (`TextField`, blank=`True`)
  * `cover_document` (`ForeignKey("documents.Document")`, null=`True`, blank=`True`, on_delete=`SET_NULL`)
  * `created_at` (`DateTimeField`, auto_now_add=`True`)
* **`WorkAppearance`** :
  * `work` (`ForeignKey(Work)`, on_delete=`CASCADE`, related_name=`"appearances"`)
  * `entity` (`ForeignKey(Entity)`, on_delete=`CASCADE`, related_name=`"work_appearances"`)
  * `role_label` (`CharField(max_length=100)`, blank=`True` — ex. *Lieu principal*, *Antagoniste*, *Mentionné uniquement*)
  * `work_notes_markdown` (`TextField`, blank=`True` — état ou rôle spécifique de l'entité dans cette œuvre sans altérer sa fiche Canon générale)
  * Contrainte `UniqueConstraint(fields=["work", "entity"])`.

---

## 7. App `timeline` — Chronologie Fictive

Conçue pour gérer n'importe quel calendrier imaginaire, des années négatives, des datations floues et l'insertion facile d'événements intercalaires sans jamais utiliser de `DateField` grégorien.

### 7.1 Modèles (2 tables)

#### `Era`
* `name` (`CharField(max_length=120)`, unique — ex. *Âge des Brumes*, *Ère des Piliers*)
* `slug` (`SlugField(max_length=130)`, unique)
* `order_index` (`IntegerField`, db_index=`True` — définit l'ordre chronologique global entre ères, accepte les entiers négatifs)
* `display_span` (`CharField(max_length=120)`, blank=`True` — libellé libre, ex. *« Avant la Fracture »*, *« Cycles 1 à 800 »*)
* `description` (`TextField`, blank=`True`)
* `color` (`CharField(max_length=7)`, default=`"#475569"`)
* `class Meta`: `ordering = ["order_index", "id"]`.

#### `TimelineEvent`
* `era` (`ForeignKey(Era)`, on_delete=`PROTECT`, related_name=`"events"`)
* `sort_order` (`DecimalField(max_digits=14, decimal_places=4)`, db_index=`True` — position numérique relative au sein de l'ère ; accepte des valeurs négatives et décimales comme `-400.0000`, `12.0000`, `12.5000` pour intercaler un événement à tout moment sans renuméroter la frise)
* `display_date` (`CharField(max_length=120)` — affichage libre, ex. *« Vers l'an -400 »*, *« 3e Lune du Cycle 42 »*)
* `title` (`CharField(max_length=200)`)
* `slug` (`SlugField(max_length=210)`, unique)
* `importance` (`CharField(max_length=15)`, choices : `MINOR` *Mineur*, `MAJOR` *Majeur*, `TURNING_POINT` *Point de bascule*, default=`MAJOR`)
* `canon_status` (`CharField(max_length=15)`, choices : `CANON`, `DRAFT`, `HYPOTHESIS`, `RETCON`, default=`DRAFT`)
* `summary` (`TextField`, blank=`True`)
* `body_markdown` (`TextField`, blank=`True` — supporte les liens `[[...]]` et l'intégration `![[doc:...]]`)
* `author_notes` (`TextField`, blank=`True`)
* `entities` (`ManyToManyField("lore.Entity")`, blank=`True`, related_name=`"timeline_events"`)
* `works` (`ManyToManyField("lore.Work")`, blank=`True`, related_name=`"timeline_events"`)
* `documents` (`ManyToManyField("documents.Document")`, blank=`True`, related_name=`"timeline_events"`)
* `created_at` (`DateTimeField`, auto_now_add=`True`)
* `updated_at` (`DateTimeField`, auto_now=`True`)
* `class Meta`: `ordering = ["era__order_index", "sort_order", "id"]`.

---

## 8. App `cartography` — Cartes Interactives Tuilées

Permet de transformer n'importe quelle carte papier scannée ou illustration numérique haute définition (PNG, JPG, WebP) en une carte interactive navigable (zoom/pan fluide façon Google Maps via **Leaflet `CRS.Simple`**), sur laquelle sont positionnés de vrais objets Django en **coordonnées normalisées**.

### 8.1 Principe technique des coordonnées normalisées & du tuilage
1. **Découpage automatique en pyramide de tuiles (Pillow)** : à partir du fichier image rattaché à une `WorldMap`, un service Python (`cartography/services/tiling.py`) calcule les dimensions (`width_px`, `height_px`), détermine le nombre de niveaux de zoom (`0..max_zoom` jusqu'à la résolution native) et génère des tuiles carrées de `256x256` pixels enregistrées dans `media/cartography/tiles/<map_slug>/<z>/<x>/<y>.webp` (avec fallback PNG). Le navigateur ne télécharge que les tuiles visibles à l'écran.
2. **Coordonnées normalisées (`0.000000` à `1.000000`)** : toutes les positions (`MapPin.x_norm`, `MapPin.y_norm`) et sommets de zones (`MapZone.coordinates`) sont stockés en pourcentage de la largeur et de la hauteur de l'image (origine `0, 0` en haut à gauche).
   * **Avantage majeur** : remplacer ultérieurement le scan papier par une version redessinée ou de plus haute résolution (à ratio identique) puis relancer la régénération des tuiles conserve **toutes les épingles et frontières exactement au bon endroit**, sans jamais repositionner manuellement quoi que ce soit.

### 8.2 Modèles (4 tables)

#### `WorldMap`
* `title` (`CharField(max_length=150)` — ex. *Carte du Monde*, *Archipel d'Est*, *Plan de la Capitale*)
* `slug` (`SlugField(max_length=160)`, unique)
* `description` (`TextField`, blank=`True`)
* `parent_map` (`ForeignKey("self")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"child_maps"`)
* `source_document` (`ForeignKey("documents.Document")`, on_delete=`PROTECT`, related_name=`"world_maps"` — l'image source stockée dans le coffre `documents`)
* `width_px` (`PositiveIntegerField`, default=`0` — renseigné automatiquement lors du tuilage)
* `height_px` (`PositiveIntegerField`, default=`0` — renseigné automatiquement lors du tuilage)
* `max_zoom` (`PositiveSmallIntegerField`, default=`0` — calculé automatiquement lors du tuilage)
* `tile_status` (`CharField(max_length=15)`, choices : `PENDING` *En attente*, `READY` *Prête*, `FAILED` *Erreur*, default=`PENDING`)
* `tile_error` (`TextField`, blank=`True`)
* `scale_reference_distance` (`DecimalField(max_digits=12, decimal_places=2)`, null=`True`, blank=`True` — distance réelle correspondant à la largeur totale de la carte, permettant l'outil de mesure de distance entre deux points)
* `scale_unit` (`CharField(max_length=30)`, default=`"km"`, blank=`True` — ex. `km`, `lieues`, `m`, `jours de marche`)
* `canon_status` (`CharField(max_length=15)`, choices : `CANON`, `DRAFT`, `HYPOTHESIS`, `RETCON`, default=`DRAFT`)
* `works` (`ManyToManyField("lore.Work")`, blank=`True`, related_name=`"maps"`)
* `created_at` (`DateTimeField`, auto_now_add=`True`)
* `updated_at` (`DateTimeField`, auto_now=`True`)

#### `MapLayer`
Calques activables/désactivables par carte (ex. *Villes & Cités*, *Ruines & Donjons*, *Frontières politiques*, *Routes commerciales*, *Notes secrètes*).
* `world_map` (`ForeignKey(WorldMap)`, on_delete=`CASCADE`, related_name=`"layers"`)
* `name` (`CharField(max_length=100)`)
* `slug` (`SlugField(max_length=110)`)
* `color` (`CharField(max_length=7)`, default=`"#2563eb"`)
* `is_visible_by_default` (`BooleanField`, default=`True`)
* `is_author_only` (`BooleanField`, default=`False` — masqué en mode Lecteur)
* `sort_order` (`PositiveIntegerField`, default=`0`)
* Contrainte `UniqueConstraint(fields=["world_map", "slug"])`.

#### `MapPin` (Marqueur localisé sur une carte)
* `world_map` (`ForeignKey(WorldMap)`, on_delete=`CASCADE`, related_name=`"pins"`)
* `layer` (`ForeignKey(MapLayer)`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"pins"`)
* `label` (`CharField(max_length=150)` — si laissé vide et `linked_entity` renseigné, hérite automatiquement de `linked_entity.name`)
* `x_norm` (`DecimalField(max_digits=7, decimal_places=6)` — validé dans `[0.000000, 1.000000]`)
* `y_norm` (`DecimalField(max_digits=7, decimal_places=6)` — validé dans `[0.000000, 1.000000]`)
* `linked_entity` (`ForeignKey("lore.Entity")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"map_pins"` — fiche de lore associée : ville, monument, région…)
* `target_map` (`ForeignKey(WorldMap)`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"incoming_portal_pins"` — permet de plonger d'une carte du monde vers le plan détaillé d'une ville ou d'une région)
* `icon` (`CharField(max_length=50)`, blank=`True`)
* `color` (`CharField(max_length=7)`, blank=`True` — surcharge optionnelle de la couleur de catégorie/calque)
* `tooltip_text` (`CharField(max_length=255)`, blank=`True`)
* `era_start` (`ForeignKey("timeline.Era")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"pins_starting"`)
* `era_end` (`ForeignKey("timeline.Era")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"pins_ending"`)
* `created_at` (`DateTimeField`, auto_now_add=`True`)
* **Validation `clean()`** : `0 <= x_norm <= 1`, `0 <= y_norm <= 1` ; si `layer` est renseigné, `layer.world_map == world_map` ; si `era_start` et `era_end` sont renseignés, `era_start.order_index <= era_end.order_index` ; `target_map != world_map`.

#### `MapZone` (Polygones de frontières, régions ou tracés de routes)
* `world_map` (`ForeignKey(WorldMap)`, on_delete=`CASCADE`, related_name=`"zones"`)
* `layer` (`ForeignKey(MapLayer)`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"zones"`)
* `name` (`CharField(max_length=150)`)
* `geometry_type` (`CharField(max_length=15)`, choices : `POLYGON` *Zone / Frontière*, `POLYLINE` *Route / Fleuve*, default=`POLYGON`)
* `coordinates` (`JSONField` — liste ordonnée de points normalisés `[[x1, y1], [x2, y2], ...]` avec chaque valeur dans `[0.0, 1.0]`)
* `linked_entity` (`ForeignKey("lore.Entity")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"map_zones"`)
* `color` (`CharField(max_length=7)`, default=`"#2563eb"`)
* `fill_opacity` (`DecimalField(max_digits=3, decimal_places=2)`, default=`Decimal("0.20")`)
* `era_start` (`ForeignKey("timeline.Era")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"zones_starting"`)
* `era_end` (`ForeignKey("timeline.Era")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"zones_ending"`)
* **Validation `clean()`** : minimum 3 points pour `POLYGON` et 2 points pour `POLYLINE`, toutes les coordonnées comprises entre `0.0` et `1.0`.

---

## 9. App `conlang` — Atelier de Langues Construites & Lexique

Permet de bâtir les langues, dialectes et lexiques de l'univers afin d'assurer une cohérence linguistique et toponymique (noms de lieux, personnages, ordres, artefacts) à travers toutes les œuvres.

### 9.1 Modèles (3 tables)

#### `Language`
* `name` (`CharField(max_length=120)`, unique — ex. *Haut-Valérien*, *Ancien Francique Magitech*)
* `slug` (`SlugField(max_length=130)`, unique)
* `parent_language` (`ForeignKey("self")`, null=`True`, blank=`True`, on_delete=`SET_NULL`, related_name=`"child_languages"` — permet de modéliser familles de langues, langues-mères et dialectes)
* `status` (`CharField(max_length=20)`, choices : `LIVING` *Langue vivante*, `DEAD` *Langue morte / Ancienne*, `LITURGICAL` *Liturgique / Savante*, `CONSTRUCTED` *Artificielle in-universe*, default=`LIVING`)
* `canon_status` (`CharField(max_length=15)`, choices : `CANON`, `DRAFT`, `HYPOTHESIS`, `RETCON`, default=`DRAFT`)
* `summary` (`TextField`, blank=`True`)
* `phonology_markdown` (`TextField`, blank=`True` — inventaire des sons, voyelles/consonnes, structure syllabique, règles de prononciation)
* `grammar_markdown` (`TextField`, blank=`True` — syntaxe, ordre des mots, déclinaisons, conjugaisons, affixes)
* `naming_rules_markdown` (`TextField`, blank=`True` — conventions de formation des prénoms, patronymes et toponymes)
* `author_notes` (`TextField`, blank=`True`)
* `speakers` (`ManyToManyField("lore.Entity")`, blank=`True`, related_name=`"languages"` — peuples, régions ou factions parlant cette langue)
* `documents` (`ManyToManyField("documents.Document")`, blank=`True`, related_name=`"languages"` — grilles d'alphabet, calligraphies, tableaux scannés)
* `created_at` (`DateTimeField`, auto_now_add=`True`)
* `updated_at` (`DateTimeField`, auto_now=`True`)

#### `PartOfSpeech`
Natures grammaticales configurables (ex. *Nom*, *Verbe*, *Adjectif*, *Racine*, *Préfixe*, *Suffixe*, *Toponyme*, *Expression*).
* `name` (`CharField(max_length=60)`, unique)
* `abbreviation` (`CharField(max_length=15)`, blank=`True` — ex. `n.`, `v.`, `adj.`, `rac.`)

#### `LexiconEntry` (Entrée du dictionnaire)
* `language` (`ForeignKey(Language)`, on_delete=`CASCADE`, related_name=`"lexicon_entries"`)
* `word` (`CharField(max_length=120)`, db_index=`True` — graphie romanisée ou principale)
* `native_script` (`CharField(max_length=150)`, blank=`True` — écriture dans un alphabet natif/Unicode si utilisé)
* `pronunciation` (`CharField(max_length=150)`, blank=`True` — API / IPA ou phonétique simplifiée)
* `part_of_speech` (`ForeignKey(PartOfSpeech)`, on_delete=`PROTECT`, related_name=`"entries"`)
* `translation` (`CharField(max_length=255)`, db_index=`True` — sens principal en français)
* `definition_markdown` (`TextField`, blank=`True` — nuances d'usage, exemples de phrases)
* `etymology_notes` (`TextField`, blank=`True` — explication libre de l'origine du mot)
* `derived_from` (`ManyToManyField("self")`, symmetrical=`False`, blank=`True`, related_name=`"derivatives"` — graphe étymologique reliant un mot composé ou dérivé à ses racines, y compris depuis une `parent_language`)
* `linked_entities` (`ManyToManyField("lore.Entity")`, blank=`True`, related_name=`"lexicon_references"` — lie un mot ou une racine aux lieux/personnages qui le portent dans le lore)
* `created_at` (`DateTimeField`, auto_now_add=`True`)
* `updated_at` (`DateTimeField`, auto_now=`True`)
* Contrainte `UniqueConstraint(fields=["language", "word", "part_of_speech"])`.

---

## 10. Services Métier Transversaux (`services/`)

### 10.1 Moteur Markdown, Liens Wiki & Intégration Documentaire (`lore/services/markdown_engine.py`)
* Parse le Markdown avec support des titres (génération automatique d'une **table des matières**), tableaux, citations, listes et notes de bas de page, suivi d'une sanitisation HTML stricte.
* **Résolution `[[...]]`** :
  * Syntaxes supportées : `[[Cité de Verre]]` et `[[Cité de Verre|la capitale]]`.
  * Résolution insensible à la casse sur `Entity.slug`, `Entity.name` et `Entity.aliases`.
  * Si la fiche existe (et est visible selon le rôle courant) : rend un lien interne avec aperçu au survol.
  * Si aucune fiche ne correspond : rend en mode Auteur un **lien rouge** distinct menant directement au formulaire de création pré-rempli (`?name=Cité+de+Verre`) ; en mode Lecteur, affiche le texte brut sans lien cassé.
* **Résolution `![[doc:...]]`** :
  * Syntaxes supportées : `![[doc:carte-nord]]` et `![[doc:carte-nord|Croquis original]]`.
  * Rend une image intégrée (`<figure>`) si `doc.is_image` est vrai, ou une carte fichier cliquable sinon.
* **Synchronisation `sync_wikilinks(entity)`** : appelée dans `transaction.atomic()` à la sauvegarde d'une entité ; met à jour `WikiLink` de manière idempotente et appelle `reconcile_unresolved_wikilinks(entity)` lors de la création ou du renommage/ajout d'alias d'une fiche.

### 10.2 Instanciation de Templates (`lore/services/templates.py`)
* `build_initial_data_from_template(template: EntityTemplate) -> dict` : prépare les données initiales d'une nouvelle `Entity` (copie profonde de `default_attributes`, `body_markdown_skeleton`, `author_notes_skeleton`, `default_category`, `default_tags`) sans créer de dépendance dynamique.

### 10.3 Recherche Unifiée & Filtres de Périmètre (`lore/services/search.py`)
* Recherche globale rapide couvrant simultanément : `Entity` (`name`, `aliases`, `summary`, `body_markdown`), `TimelineEvent`, `WorldMap`, `MapPin`, `Language`, `LexiconEntry` (`word`, `translation`, `etymology_notes`) et `Document` (`title`, `notes`, `tags`).
* Filtres combinables : par **Œuvre (`work`)**, par **Statut Canon (`canon_status`)**, par **Catégorie** et respect automatique du mode **Lecteur** (exclusion stricte des non-`CANON` et des `author_notes`).

### 10.4 Tuilage & Calculs Cartographiques (`cartography/services/tiling.py`)
* `generate_map_tiles(world_map: WorldMap)` :
  * Charge l'image depuis `world_map.source_document.file` avec Pillow (gestion sûre de `Image.MAX_IMAGE_PIXELS` pour les scans haute résolution).
  * Calcule `max_zoom` tel que `256 * (2 ** max_zoom) >= max(width_px, height_px)`.
  * Génère proprement la pyramide `z = 0..max_zoom` dans un dossier temporaire puis remplace atomiquement `media/cartography/tiles/<map_slug>/` pour éviter toute corruption en cas d'erreur.
  * Met à jour `width_px`, `height_px`, `max_zoom`, `tile_status = READY` (ou `FAILED` + `tile_error`).
* `compute_map_distance(world_map, x1, y1, x2, y2) -> Decimal | None` : calcule la distance réelle entre deux points normalisés à partir du ratio `width_px / height_px` et de `scale_reference_distance`.
* Commande management dédiée `manage.py rebuild_map_tiles [<map_slug>]` pour régénérer les tuiles à tout moment.

### 10.5 Export Markdown Souverain (`lore/services/export_markdown.py`)
* Fonction `build_universe_markdown_zip(work_slug: str | None = None, canon_only: bool = False) -> BytesIO` :
  * Exporte l'univers complet (ou filtré sur une œuvre) sous forme d'une archive `.zip` propre et lisible hors ligne :
    * `entities/<category_slug>/<entity_slug>.md` (avec frontmatter YAML : titre, alias, catégorie, statut canon, attributs personnalisés, œuvres, relations).
    * `timeline/<era_order>_<era_slug>.md`.
    * `conlang/<language_slug>/overview.md` et `lexicon.md`.
    * `media/` contenant les fichiers `Document` référencés.
  * **Aucun export spécifique à un moteur de jeu.**

---

## 11. Interface Utilisateur & Expérience Créative

### 11.1 Interface Créative Principale (`/`)
Construite avec **Templates Django + Tailwind CSS + HTMX + Leaflet**, pensée pour le confort de lecture et la rapidité de saisie (thème clair/sombre soigné) :

1. **Barre de navigation persistante** :
   * Accès direct aux sections : **Accueil**, **Encyclopédie**, **Chronologie**, **Cartes**, **Langues**, **Coffre documentaire**, **Œuvres**.
   * **Palette de recherche instantanée (`Ctrl+K`)** en HTMX (résultats groupés par type).
   * **Sélecteur de périmètre global** : « Tout l'univers » ou une `Work` spécifique.
   * **Bouton rapide « + Nouvelle fiche »** (avec choix direct d'un `EntityTemplate` ou fiche vierge) et bascule **« Aperçu Lecteur »** pour les auteurs.
2. **Tableau de bord créatif (`/`)** :
   * Dernières fiches modifiées, liste des **liens rouges les plus mentionnés** (pour repérer immédiatement les pages à créer), accès rapide aux cartes et aux œuvres en cours, statistiques sobres (fiches par statut canon, mots dans les lexiques).
3. **Fiche d'entité (`/lore/<slug>/`)** :
   * Mise en page 3 zones responsive : Table des matières auto-générée (gauche) / Article Markdown aéré avec médias intégrés et galerie `Document` (centre) / **Infoboîte latérale** (droite : image de couverture, statut canon, attributs personnalisés, relations sortantes et entrantes regroupées par type, apparitions dans les œuvres, liens directs vers les épingles sur les cartes et vers les mots associés dans `conlang`).
   * En bas de page : **Rétroliens automatiques**, frise mini des événements chronologiques mentionnant l'entité, et bloc repliable **« Notes d'auteur »** (visible uniquement en mode Auteur).
4. **Éditeur de fiche (`/lore/<slug>/edit/` et `/lore/new/?template=...`)** :
   * Éditeur Markdown côte à côte avec prévisualisation HTMX en direct.
   * Auto-complétion interactive à la saisie de `[[` (propose les fiches existantes et leurs alias).
   * Sélecteur modal HTMX pour attacher ou insérer un `Document` (`![[doc:...]]`) ou en uploader un nouveau sans quitter la page d'édition.
   * Édition ergonomique des attributs clé/valeur de l'infoboîte, des relations typées et des apparitions par œuvre.
5. **Explorateur de Chronologie (`/timeline/`)** :
   * Frise verticale claire regroupée par `Era`, filtrable en HTMX par Ère, Œuvre, Entité impliquée, Importance et Statut Canon.
   * Bouton d'ajout rapide d'événement avec suggestion d'index `sort_order` entre deux événements existants.
6. **Cartographie Interactive (`/maps/<slug>/`)** :
   * Plein écran Leaflet `CRS.Simple` chargeant la pyramide de tuiles.
   * Panneau latéral : sélection des calques (`MapLayer`), filtre par Ère (curseur ou sélecteur) et par Œuvre, recherche d'épingle, outil de **mesure de distance** (si `scale_reference_distance` est configuré).
   * Clic sur un `MapPin` : panneau d'aperçu avec résumé de la `linked_entity`, lien vers la fiche complète et bouton « Ouvrir la sous-carte » si `target_map` est défini.
   * **Mode Édition carte (Auteurs uniquement)** : cliquer sur la carte pour poser un `MapPin` (conversion automatique en `x_norm` / `y_norm`), glisser-déposer une épingle pour ajuster sa position, tracer des polygones/routes (`MapZone`) à la souris, et sauvegarder via des endpoints JSON/HTMX protégés CSRF.
7. **Atelier de Langues (`/conlang/<slug>/`)** :
   * Onglets **Vue d'ensemble & Phonologie**, **Grammaire**, **Règles de nommage** et **Dictionnaire**.
   * Dictionnaire avec recherche instantanée (mot, traduction, nature grammaticale), affichage de l'arbre étymologique (`derived_from` et mots dérivés `derivatives`), et **outil d'aide à la création de noms** (sélection rapide de 2 ou 3 racines du lexique pour forger un mot composé et l'enregistrer immédiatement dans le dictionnaire).
8. **Coffre Documentaire (`/documents/`)** :
   * Grille visuelle (miniatures pour les images, icônes pour les PDF/fichiers), filtrage par `DocumentTag`, recherche, upload rapide, vue de détail listant où le document est utilisé (fiches, cartes, événements, langues) et téléchargement `.zip` de la sélection.

### 11.2 Back-Office Django Unfold (`/admin/`)
Réservé aux utilisateurs `AUTHOR` / superusers, organisé en sections latérales cohérentes :
* **Encyclopédie** : Entités, Templates de fiches, Catégories, Tags, Relations, Types de relations, Liens Wiki (lecture seule pour audit des liens rouges), Œuvres.
* **Chronologie** : Ères, Événements.
* **Cartographie** : Cartes (avec action en masse **« Régénérer les tuiles »**), Calques, Épingles, Zones.
* **Langues Construites** : Langues, Natures grammaticales, Entrées lexicales.
* **Coffre Documentaire** : Documents (avec action **« Télécharger l'archive ZIP »**), Tags documentaires.
* **Administration** : Utilisateurs (`accounts`) et action globale **« Exporter l'univers en Markdown (.zip) »**.

---

## 12. Tests Automatisés Requis (Données Fictives Uniquement)

Chaque application doit disposer de sa propre suite de tests (`<app>/tests/`) exécutable via `poetry run pytest` :

1. **`accounts`** : contrôle d'accès strict `AUTHOR` vs `READER`, masquage des brouillons et des `author_notes` en mode Lecteur et en mode Aperçu Lecteur.
2. **`documents`** : upload, validation des extensions autorisées, détection `is_image`, unicité des slugs, export `.zip` avec gestion des collisions.
3. **`lore`** :
   * Instanciation depuis un `EntityTemplate` et vérification que la modification ultérieure du template n'altère pas les fiches déjà créées.
   * Parsing Markdown sécurisé (rejet XSS), génération TOC, résolution `[[...]]` par nom, slug et alias, création de liens rouges, génération des rétroliens et réconciliation automatique lors de la création de la fiche cible.
   * Rendu `![[doc:...]]` (image vs fichier non-image).
   * Relations typées (affichage direct + inverse, rejet d'auto-relation) et `WorkAppearance` (filtrage par œuvre).
   * Export Markdown `.zip` complet et filtré par œuvre / canon.
4. **`timeline`** : tri exact sur plusieurs `Era` avec `order_index` négatifs et `sort_order` négatifs/décimaux, filtrage par entité et par œuvre.
5. **`cartography`** : génération réelle d'une pyramide de tuiles sur une image Pillow générée en mémoire, validation stricte des coordonnées normalisées `[0, 1]`, calcul de distance via `scale_reference_distance`, persistance des positions lors d'un remplacement de `source_document`, filtrage des épingles par ère et par calque `is_author_only`.
6. **`conlang`** : hiérarchie `parent_language`, unicité `(language, word, part_of_speech)`, graphe étymologique `derived_from` / `derivatives`, recherche bilingue mot/traduction et lien vers `lore.Entity`.

---

## 13. Consignes Directes pour Claude Code

À partir de ce `SPEC.md` :
1. **Conçois la roadmap complète d'implémentation** dans l'ordre logique du graphe de dépendances (`accounts` -> `documents` -> `lore` -> `timeline` -> `cartography` -> `conlang` -> exports & déploiement Docker), en découpant le travail en **étapes et tickets atomiques indépendants** compatibles avec une exécution en `git worktree` (`tasks/queue/`).
2. **Ne commence à écrire aucun code** avant ma validation de la roadmap et de l'architecture des fichiers.
3. Crée ensuite **`CLAUDE.md`** à la racine du dépôt en reprenant les conventions non négociables (graphe de dépendances, interdiction d'écriture cross-app hors `services/`, absence de `GenericForeignKey`, absence de `document_type`, anglais dans le code/tests et français dans l'interface, aucune donnée personnelle en seed).
4. Après chaque ticket ou étape, lance systématiquement la suite complète `poetry run pytest` et vérifie qu'aucune régression n'est introduite sur les applications précédentes.
