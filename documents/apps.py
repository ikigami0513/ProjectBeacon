from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    """Document vault: uploaded files and their free tags (dependency level 1)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "documents"
    verbose_name = "Coffre documentaire"
