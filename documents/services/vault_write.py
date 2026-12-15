"""Write operations of the vault pages, author mode only (D-015).

The views are guarded by :func:`documents.decorators.author_mode_required`; nothing here checks
the role or the display mode.

The original file name may contain personal data: it is only used for its extension (see
``documents.models.document_upload_path``) and never reaches the title, the slug, the storage
name or a message.
"""

from collections.abc import Iterable

from django.core.exceptions import ValidationError
from django.core.files import File
from django.db import transaction

from documents.models import Document, DocumentTag

# D-015: vault uploads only. The admin is not limited.
MAX_UPLOAD_SIZE_BYTES = 50 * 1024 * 1024

_MEBIBYTE = 1024 * 1024


def format_upload_limit() -> str:
    """Human-readable, French limit, e.g. ``"50 Mo"`` (read at call time)."""
    mebibytes, remainder = divmod(MAX_UPLOAD_SIZE_BYTES, _MEBIBYTE)
    if mebibytes and not remainder:
        return f"{mebibytes} Mo"
    return f"{MAX_UPLOAD_SIZE_BYTES} octets"


def validate_upload_size(file: File) -> None:
    """Reject empty files and files above :data:`MAX_UPLOAD_SIZE_BYTES`.

    Shared by ``DocumentUploadForm`` and :func:`create_document`. The messages never include
    the original file name.
    """
    if not file.size:
        raise ValidationError("Le fichier envoyé est vide.", code="empty")
    if file.size > MAX_UPLOAD_SIZE_BYTES:
        raise ValidationError(
            "Le fichier dépasse la taille maximale autorisée (%(limit)s).",
            code="file_too_large",
            params={"limit": format_upload_limit()},
        )


def create_document(
    *,
    title: str,
    file: File,
    tags: Iterable[DocumentTag],
    notes: str,
    uploaded_by,
) -> Document:
    """Validate and store a new document, then attach its tags.

    ``full_clean()`` runs before anything is written: ``FileExtensionValidator`` does not run
    with ``save()`` alone. The slug is always generated from the title. If saving the row or
    the tags fails once the file is written, the file is deleted and the exception re-raised.
    Raises :class:`~django.core.exceptions.ValidationError` for invalid input.
    """
    validate_upload_size(file)
    document = Document(
        title=title.strip(),
        file=file,
        notes=notes,
        uploaded_by=uploaded_by,
    )
    document.full_clean()

    stored_name = None
    try:
        with transaction.atomic():
            # Writes the file under the name built by ``document_upload_path``.
            document.file.save(file.name, file, save=False)
            stored_name = document.file.name
            document.save()
            document.tags.set(tags)
    except BaseException:
        if stored_name:
            document.file.storage.delete(stored_name)
        raise
    return document
