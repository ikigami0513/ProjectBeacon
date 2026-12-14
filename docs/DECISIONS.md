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

## À trancher plus tard
- **Service des médias en production** (ticket 090) : WhiteNoise ne sert pas `media/`. Options : vue
  Django protégée par authentification, ou conteneur Caddy dans `docker-compose.yml`.
