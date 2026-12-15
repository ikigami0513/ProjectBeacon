# ProjectBeacon

Self-hosted universe bible and worldbuilding workshop (Django).

- Product spec: [`SPEC.md`](SPEC.md)
- Ticket plan: [`docs/ROADMAP.md`](docs/ROADMAP.md)
- Architecture decisions: [`docs/DECISIONS.md`](docs/DECISIONS.md)
- Rules for coding agents: [`CLAUDE.md`](CLAUDE.md)

## Requirements

- Python 3.14 (3.13 minimum)
- Poetry 2.x
- Node.js (Tailwind CSS, from ticket 001 on)

## Installation

```bash
poetry env use python3.14
poetry install
poetry run python manage.py migrate
poetry run python manage.py createsuperuser
poetry run python manage.py tailwind install
```

`manage.py` uses `config.settings.dev` by default; no environment variable is needed in
development. Production variables are documented in [`.env.example`](.env.example).

## Running the project

```bash
poetry run python manage.py tailwind dev
```

Starts the Django server on <http://127.0.0.1:8001/> and the Tailwind watcher together, through
`honcho` and [`Procfile.tailwind`](Procfile.tailwind) (change the port there). `Ctrl+C` stops both.

The watcher reacts to edited templates, not to newly created ones: after adding a template, save any
existing template or restart the command.

## Checks

```bash
poetry run python manage.py check
poetry run python manage.py makemigrations --check --dry-run
poetry run ruff check .
poetry run ruff format --check .
poetry run pytest
```

## Autonomous tickets

```bash
poetry run python scripts/run_queue.py --dry-run   # preview the tasks/queue/ backlog
poetry run python scripts/run_queue.py             # run one ticket in an isolated worktree
```
