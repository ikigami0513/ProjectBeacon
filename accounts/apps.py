from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Users and consultation modes (dependency level 0)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
    verbose_name = "Comptes"
