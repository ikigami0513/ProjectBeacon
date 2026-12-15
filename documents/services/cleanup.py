"""Removal of stored files no longer referenced by any document (D-015, ticket 026).

When a ``Document`` is deleted or its file replaced, the old original **and** its thumbnails are
deleted from the storage, whatever the path (vault, admin, admin bulk action, code). The model
signals of ``documents/signals.py`` only call the functions below:

* ``pre_save``: :func:`remember_stored_file` reads the file name currently stored in the
  database (only for an instance that has a ``pk``);
* ``post_save``: :func:`schedule_replaced_file_cleanup` compares it with the new name;
* ``pre_delete``: :func:`remember_stored_file` again, so that a stale or deferred instance still
  cleans up the file its row really references;
* ``post_delete`` (also sent by ``queryset.delete()``): :func:`schedule_deleted_file_cleanup`.

The deletion always runs in ``transaction.on_commit(..., robust=True)``: a rolled-back
transaction deletes nothing, and an unexpected error in one cleanup is logged by Django without
causing a 500 or blocking the following cleanups.

Deletion is permanent, so :func:`delete_unreferenced_file` checks the database at deletion time
that **no** ``Document`` row, including the document itself, references the name (no
``exclude(pk=...)``): after ``document.file = new`` then ``save(update_fields=["title"])``, the
in-memory name changed but the row still references the old file, which must be kept.

It also keeps a replaced file when its replacement is missing from the storage. Saving a stale
instance (loaded before someone else replaced the file) writes back a name whose file is already
deleted: deleting the current file too would leave the document with no file at all.

Accepted limits, deliberately not handled:

* if a replacement is rolled back, the old file is kept but the **new** one, already written to
  the storage, stays orphaned;
* ``queryset.update(file=...)`` sends no signal and therefore cleans nothing up;
* loading a fixture (``raw=True``) over an existing document keeps the previous file.
"""

import logging
from functools import partial

from django.db import transaction

from documents.models import Document
from documents.services.thumbnails import delete_thumbnails

logger = logging.getLogger(__name__)

# Set on the instance by ``pre_save`` / ``pre_delete``, consumed by ``post_save`` / ``post_delete``.
_STORED_NAME_ATTRIBUTE = "_cleanup_stored_file_name"


def delete_unreferenced_file(name: str, replaced_by: str = "") -> None:
    """Delete the original stored as ``name`` and its thumbnails, unless still referenced.

    Does nothing for an empty name or a name referenced by any ``Document`` row. If
    ``replaced_by`` is given but missing from the storage, ``name`` may be the only copy left: it
    is kept and a warning is logged.

    A file already missing is not an error. An ``OSError`` while deleting the original is logged
    as a warning (the database is already up to date) and the thumbnails are processed anyway.
    """
    if not name or Document.objects.filter(file=name).exists():
        return
    storage = Document._meta.get_field("file").storage
    if replaced_by and not storage.exists(replaced_by):
        logger.warning("Stored file %r kept: its replacement %r is missing.", name, replaced_by)
        return
    try:
        storage.delete(name)
    except OSError as error:
        logger.warning("Stored file %r of a document not deleted: %s", name, error)
    try:
        delete_thumbnails(name)
    except OSError as error:
        logger.warning("Thumbnails of stored file %r not deleted: %s", name, error)


def _schedule(name: str, replaced_by: str = "") -> None:
    if name:
        transaction.on_commit(partial(delete_unreferenced_file, name, replaced_by), robust=True)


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
    current = document.file.name or ""
    if previous != current:
        _schedule(previous, replaced_by=current)


def schedule_deleted_file_cleanup(document: Document) -> None:
    """After a deletion, schedule the cleanup of the file the deleted row referenced."""
    _schedule(document.__dict__.pop(_STORED_NAME_ATTRIBUTE, ""))
