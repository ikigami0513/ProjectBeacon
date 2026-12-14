"""Settings used by pytest (see pyproject.toml)."""

from .base import *  # noqa: F403

DEBUG = False

SECRET_KEY = "django-insecure-test-only"

ALLOWED_HOSTS = ["testserver", "localhost"]

# Fast hashing: tests create many users.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Tests never depend on collectstatic or compiled CSS.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# No collectstatic in tests: WhiteNoise finds files lazily, as in development.
WHITENOISE_AUTOREFRESH = True
