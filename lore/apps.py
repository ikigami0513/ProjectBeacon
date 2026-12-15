from django.apps import AppConfig


class LoreConfig(AppConfig):
    """Encyclopedia: entities, their taxonomies and typed relations (dependency level 2)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "lore"
    verbose_name = "Encyclopédie"
