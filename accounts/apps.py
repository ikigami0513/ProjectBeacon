from django.apps import AppConfig

# Imported as a module: a bare ``AdminConfig`` name here would count as a default config.
from django.contrib.admin import apps as admin_apps


class AccountsConfig(AppConfig):
    """Users and consultation modes (dependency level 0)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
    verbose_name = "Comptes"


class BeaconAdminConfig(admin_apps.AdminConfig):
    """Replaces ``django.contrib.admin`` in ``INSTALLED_APPS`` to install ``BeaconAdminSite``."""

    default = False
    default_site = "accounts.admin_site.BeaconAdminSite"
