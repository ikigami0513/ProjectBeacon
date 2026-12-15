from django.apps import AppConfig
from django.db.models.signals import post_delete, post_save, pre_delete, pre_save


class DocumentsConfig(AppConfig):
    """Document vault: uploaded files and their free tags (dependency level 1)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "documents"
    verbose_name = "Coffre documentaire"

    def ready(self) -> None:
        from documents import signals

        document = self.get_model("Document")
        # D-015: delete the stored file and its thumbnails once it is no longer referenced.
        pre_save.connect(
            signals.remember_stored_file,
            sender=document,
            dispatch_uid="documents.remember_stored_file",
        )
        post_save.connect(
            signals.cleanup_replaced_file,
            sender=document,
            dispatch_uid="documents.cleanup_replaced_file",
        )
        pre_delete.connect(
            signals.remember_deleted_file,
            sender=document,
            dispatch_uid="documents.remember_deleted_file",
        )
        post_delete.connect(
            signals.cleanup_deleted_file,
            sender=document,
            dispatch_uid="documents.cleanup_deleted_file",
        )
