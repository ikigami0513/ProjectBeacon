# CLAUDE.md — ProjectBeacon

Self-hosted universe bible and worldbuilding workshop (Django). The product spec is `SPEC.md`;
the ordered ticket plan is `docs/ROADMAP.md`; architecture decisions are in `docs/DECISIONS.md`.
When `SPEC.md` and `docs/DECISIONS.md` disagree, `docs/DECISIONS.md` wins.
Read all three before starting any ticket.

## Non-negotiable rules

### 1. Dependency graph (DAG) — no cycles, imports only go "down"

| Level | App | May import from |
|---|---|---|
| — | `theme` (django-tailwind, presentation only, no models) | nothing |
| 0 | `accounts` | nothing |
| 1 | `documents` | `accounts` |
| 2 | `lore` | `accounts`, `documents` |
| 3 | `timeline` | `accounts`, `documents`, `lore` |
| 3 | `cartography` | `accounts`, `documents`, `lore`, `timeline` |
| 3 | `conlang` | `accounts`, `documents`, `lore` |

- This also applies to tests: `<app>/tests/` may only import factories from apps it depends on.
  Cross-app tests that need everything live in the root `tests/` package.
- `tests/test_architecture.py` enforces the graph by parsing imports. Never weaken it to make a
  ticket pass.
- **Need a lower app to know about a higher one?** Use an **extension registry** (see
  `docs/DECISIONS.md`, D-001): the lower app exposes a registry in its `services/`, and the higher
  app registers itself in `AppConfig.ready()`. Never import upward, even lazily inside a function.

### 2. Cross-app writes only through `services/`
- Never call `.save()`, `.update()`, `.delete()`, `.create()` on a model imported from another app.
- Any multi-model or cross-app logic lives in `<app>/services/` inside `transaction.atomic()`.
- Views stay thin: parse input → call a service or selector → render.

### 3. Data modelling
- **No `GenericForeignKey` / `ContentType`.** Explicit `ForeignKey` / `ManyToManyField` only.
- **No hard-coded `document_type` field** in `documents` (classification is via `DocumentTag`).
- `DecimalField` for normalized coordinates and chronological sort indexes, never floats.
- `CanonStatus` choices are defined once in `lore` and reused by `timeline`, `cartography`, `conlang`.
- Every model change ships with its migration; `makemigrations --check` must be clean.

### 4. Language
- **English**: code, model/field names, services, technical URLs, docstrings, comments, tests,
  commit messages.
- **French**: everything the user sees: `verbose_name`, `verbose_name_plural`, choice labels, form
  labels, help texts, menus, messages, templates, admin sections.

### 5. Data and privacy
- **No personal data and no real lore in seeds, fixtures or migrations.** Content is entered
  manually after deployment.
- Fictional data is generated only inside automated tests (factory-boy factories).

### 6. Security
- All Markdown is rendered server-side and sanitized with `nh3` before reaching a template.
  Never use `|safe` on anything that did not go through the Markdown engine.
- Reader mode (role `READER`, or an author in "Aperçu Lecteur") must never see non-`CANON`
  content, `author_notes`, author-only map layers, or red links. Every new view or selector must
  go through the visibility services and have a test proving it.
- Write endpoints (HTMX / JSON) are author-only and CSRF-protected.

## Stack
Python 3.13+, Poetry (`virtualenvs.in-project = true`, `package-mode = false`), Django latest stable (6.1+, see D-008),
Django Unfold (`/admin/`), SQLite in WAL mode with foreign keys on, Django templates + Tailwind CSS v4
(via `django-tailwind`, Node.js, app `theme`) + HTMX + Leaflet (`CRS.Simple`), Pillow, nh3,
pytest-django, factory-boy, ruff.

Front-end vendor files (htmx, Leaflet, plugins) live in `static/vendor/`. No CDN.

## App layout

```
<app>/
  models.py            # or models/ package when large
  admin.py apps.py urls.py forms.py
  views/               # thin views
  services/            # business logic, cross-app entry points, registries
  templates/<app>/  static/<app>/
  management/commands/
  migrations/
  tests/  factories.py, test_models.py, test_services_*.py, test_views.py
```

## Commands

```bash
poetry run python manage.py check
poetry run python manage.py makemigrations --check --dry-run
poetry run ruff check .
poetry run ruff format --check .
poetry run pytest
```

Run all of these before declaring a ticket done. The whole suite must pass, not only the current
app's tests.

## Workflow

### Autonomous mode (`scripts/run_queue.py`, isolated git worktree)
- Implement **only** the ticket's scope. If something outside the scope blocks you, stop and
  explain it in the summary instead of working around it.
- Do not add dependencies (`poetry add`, `npm install` are unavailable). If one is missing,
  report it.
- No network access: do not try to download vendor files.
- Never run `git commit` or `git push`.
- You do not need to build the Tailwind CSS. Tests must never depend on compiled CSS.
- Tick the ticket in `docs/ROADMAP.md`.
- Write the next logical ticket draft to `.claude_next_ticket_draft.md` at the repository root,
  following `tasks/TEMPLATE.md` and `docs/ROADMAP.md`, sized for a 5–10 minute review.
- End with a 3-to-5 bullet summary **in French**: files created, and the points the reviewer
  should check.

### Interactive mode (with the developer)
- Propose a plan before writing code; wait for approval.
- At the end of the session: update `docs/ROADMAP.md` and `docs/DECISIONS.md` if a decision was
  made, and put the next ticket draft in `tasks/drafts/`.

### Tickets
- File name: `NNN-app-slug.md` (e.g. `031-lore-entity-model.md`); the queue is processed in
  lexical order. Decades group phases; free numbers allow later insertions.
- Agent branch: `agent/<ticket-file-stem>`.
- `tasks/queue|drafts|done|failed|logs/` and `.claude/worktrees/` are local state, ignored by git.
