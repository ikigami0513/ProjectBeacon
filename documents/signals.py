"""Model signal receivers of ``documents`` (connected in ``DocumentsConfig.ready()``).

Receivers only delegate to :mod:`documents.services.cleanup` (D-015).
"""

from documents.services import cleanup


def remember_stored_file(sender, instance, raw=False, **kwargs) -> None:
    if not raw:
        cleanup.remember_stored_file(instance)


def cleanup_replaced_file(sender, instance, raw=False, **kwargs) -> None:
    if not raw:
        cleanup.schedule_replaced_file_cleanup(instance)


def remember_deleted_file(sender, instance, **kwargs) -> None:
    cleanup.remember_stored_file(instance)


def cleanup_deleted_file(sender, instance, **kwargs) -> None:
    cleanup.schedule_deleted_file_cleanup(instance)
