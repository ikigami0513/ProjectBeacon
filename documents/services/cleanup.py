"""Removal of stored files no longer referenced by any document (D-015, ticket 026).

When a ``Document`` is deleted or its file replaced, the old original **and** its thumbnails are
deleted from the storage, whatever the path (vault, admin, admin bulk action, code). The model
signals of ``documents/signals.py`` only call the functions below:

* ``pre_save``: :func:`remember_stored_file` reads the file name currently stored in the
  database (only for an instance that has a ``pk``);
* ``post_save``: :func:`schedule_replaced_file_cleanup` compares it with the new name;
* ``post_delete`` (also sent by ``queryset.delete()``): :func:`schedule_deleted_file_cleanup`.

The deletion always runs in ``transaction.on_commit(..., robust=True)``: a rolled-back
transaction deletes nothing, and an unexpected error in one cleanup is logged by Django without
causing a 500 or blocking the following cleanups.

Deletion is permanent, so :func:`delete_unreferenced_file` checks the database at deletion time
that **no** ``Document`` row, including the document itself, references the name (no
``exclude(pk=...)``): after ``document.file = new`` then ``save(update_fields=["title"])``, the
in-memory name changed but the row still references the old file, which must be kept.

Accepted limits, deliberately not handled:

* if a replacement is rolled back, the old file is kept but the **new** one, already written to
  the storage, stays orphaned;
* ``queryset.update(file=...)`` sends no signal and therefore cleans nothing up.
"""

import logging
from functools import partial

from django.db import transaction

from documents.models import Document
from documents.services.thumbnails import delete_thumbnails

logger = logging.getLogger(__name__)

# Set on the instance by ``pre_save`` and consumed by ``post_save``.
_STORED_NAME_ATTRIBUTE = "_cleanup_stored_file_name"


def delete_unreferenced_file(name: str) -> None:
    """Delete the original stored as ``name`` and its thumbnails, unless still referenced.

    Does nothing for an empty name or a name referenced by any ``Document`` row. A file already
    missing is not an error. An ``OSError`` while deleting the original is logged as a warning
    (the database is already up to date) and the thumbnails are processed anyway.
    """
    if not name or Document.objects.filter(file=name).exists():
        return
    storage = Document._meta.get_field("file").storage
    try:
        storage.delete(name)
    except OSError as error:
        logger.warning("Stored file %r of a document not deleted: %s", name, error)
    try:
        delete_thumbnails(name)
    except OSError as error:
        logger.warning("Thumbnails of stored file %r not deleted: %s", name, error)


def _schedule(name: str) -> None:
    if name:
        transaction.on_commit(partial(delete_unreferenced_file, name), robust=True)


def remember_stored_file(document: Document) -> None:
    """Remember the file name currently stored in the database for ``document``.

    Nothing is read for a new instance (no ``pk``).
    """
    if document.pk is None:
        return
    stored = Document.objects.filter(pk=document.pk).values_list("file", flat=True).first() or ""
    setattr(document, _STORED_NAME_ATTRIBUTE, stored)


def schedule_replaced_file_cleanup(document: Document) -> None:
    """After a save, schedule the cleanup of the previous file if its name changed."""
    previous = document.__dict__.pop(_STORED_NAME_ATTRIBUTE, "")
    if previous and previous != (document.file.name or ""):
        _schedule(previous)


def schedule_deleted_file_cleanup(document: Document) -> None:
    """After a deletion, schedule the cleanup of the document's file."""
    _schedule(document.file.name or "")
