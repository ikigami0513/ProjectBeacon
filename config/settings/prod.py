"""Production settings (default for wsgi/asgi). Full hardening lands in ticket 090."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import BASE_DIR, sqlite_database


def _required_env(name: str) -> str:
    """Return a mandatory environment variable or refuse to start."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"The {name} environment variable is required in production.")
    return value


def _env_list(name: str) -> list[str]:
    """Split a comma-separated environment variable into a clean list."""
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


DEBUG = False

SECRET_KEY = _required_env("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = _env_list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("The DJANGO_ALLOWED_HOSTS environment variable is required.")
CSRF_TRUSTED_ORIGINS = _env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# The SQLite file lives on its own Docker volume (ticket 091).
DATABASES = {
    "default": sqlite_database(Path(os.environ.get("DJANGO_DB_PATH", BASE_DIR / "db.sqlite3")))
}

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
