# ProjectBeacon

Bible d'univers et atelier de worldbuilding auto-hébergé (Django).

- Spécification produit : [`SPEC.md`](SPEC.md)
- Plan des tickets : [`docs/ROADMAP.md`](docs/ROADMAP.md)
- Décisions d'architecture : [`docs/DECISIONS.md`](docs/DECISIONS.md)
- Règles pour les agents : [`CLAUDE.md`](CLAUDE.md)

## Prérequis

- Python 3.14 (3.13 minimum)
- Poetry 2.x
- Node.js (Tailwind CSS, à partir du ticket 001)

## Installation

```bash
poetry env use python3.14
poetry install
poetry run python manage.py migrate
poetry run python manage.py createsuperuser
poetry run python manage.py runserver
```

`manage.py` utilise `config.settings.dev` par défaut ; aucune variable d'environnement n'est
nécessaire en développement. Les variables de production sont décrites dans
[`.env.example`](.env.example).

## Vérifications

```bash
poetry run python manage.py check
poetry run python manage.py makemigrations --check --dry-run
poetry run ruff check .
poetry run ruff format --check .
poetry run pytest
```

## Tickets autonomes

```bash
poetry run python scripts/run_queue.py --dry-run   # aperçu de la file tasks/queue/
poetry run python scripts/run_queue.py             # traite un ticket dans un worktree isolé
```
