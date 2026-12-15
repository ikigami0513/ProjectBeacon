"""ZIP download of the documents checked in the vault grid (SPEC.md §5.2, ticket 026).

The vault pages are author-mode only: nothing here filters by visibility, the view is guarded by
:func:`documents.decorators.author_mode_required`.
"""

import io
from collections.abc import Iterable

from django.core.exceptions import ValidationError
from django.db.models import Count, QuerySet, Sum

from documents.models import Document
from documents.services.exports import build_documents_zip
from documents.services.vault import clean_tag_slugs

# ``build_documents_zip`` builds the whole archive in memory: cap the stored size of a selection.
MAX_SELECTION_SIZE_BYTES = 200 * 1024 * 1024

_MEBIBYTE = 1024 * 1024


def format_selection_limit() -> str:
    """Human-readable, French limit, e.g. ``"200 Mo"`` (read at call time)."""
    mebibytes, remainder = divmod(MAX_SELECTION_SIZE_BYTES, _MEBIBYTE)
    if mebibytes and not remainder:
        return f"{mebibytes} Mo"
    return f"{MAX_SELECTION_SIZE_BYTES} octets"


def select_documents(slugs: Iterable[str]) -> QuerySet[Document]:
    """Documents whose slug is in ``slugs``; empty values, repeats and unknown slugs are ignored.

    Each document appears once, in ``Document.Meta.ordering``.
    """
    # The tag helper is generic: it strips, drops empty values and repeats.
    return Document.objects.filter(slug__in=clean_tag_slugs(slugs))


def build_selection_zip(slugs: Iterable[str]) -> io.BytesIO:
    """Return the in-memory ZIP archive of the selected documents.

    The stored sizes are summed in the database **before** anything is read, so an oversized
    selection never reaches :func:`build_documents_zip`. A selection exactly at
    :data:`MAX_SELECTION_SIZE_BYTES` is accepted. A file missing from the storage is skipped by
    :func:`build_documents_zip`.

    Raises :class:`~django.core.exceptions.ValidationError` (code ``"empty"`` or
    ``"too_large"``) with a French message.
    """
    documents = select_documents(slugs)
    totals = documents.aggregate(count=Count("pk"), size=Sum("file_size_bytes"))
    if not totals["count"]:
        raise ValidationError("Aucun document sélectionné.", code="empty")
    if (totals["size"] or 0) > MAX_SELECTION_SIZE_BYTES:
        raise ValidationError(
            "La sélection dépasse la taille maximale d'une archive (%(limit)s).",
            code="too_large",
            params={"limit": format_selection_limit()},
        )
    return build_documents_zip(documents)
