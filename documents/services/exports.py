"""ZIP export of vault documents (SPEC.md §5.2)."""

import io
import logging
import zipfile
from collections.abc import Iterable
from pathlib import PurePath

from documents.models import Document

logger = logging.getLogger(__name__)


def _archive_name(document: Document, used_names: set[str]) -> str:
    """Return ``<slug><ext>``, suffixed ``-2``, ``-3``… if the name is already taken.

    Names are compared with ``casefold()``: ``Plan.pdf`` and ``plan.pdf`` would overwrite each
    other when extracted on a case-insensitive file system (macOS, Windows).
    """
    extension = PurePath(document.file.name).suffix
    candidate, counter = f"{document.slug}{extension}", 1
    while candidate.casefold() in used_names:
        counter += 1
        candidate = f"{document.slug}-{counter}{extension}"
    return candidate


def build_documents_zip(documents: Iterable[Document]) -> io.BytesIO:
    """Build an in-memory ZIP archive holding the file of each document.

    Entries are named ``<slug><ext>`` (never the storage path) in the iteration order of
    ``documents``. A document whose file cannot be read is skipped with a warning; the archive
    stays valid, possibly empty. The returned buffer is rewound to its start.
    """
    buffer = io.BytesIO()
    used_names: set[str] = set()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for document in documents:
            if not document.file:
                logger.warning("Document %r skipped from the ZIP export: no file.", document.slug)
                continue
            try:
                with document.file.storage.open(document.file.name, "rb") as stored_file:
                    data = stored_file.read()
            except OSError:  # FileNotFoundError is a subclass of OSError.
                logger.warning(
                    "Document %r skipped from the ZIP export: file %r cannot be read.",
                    document.slug,
                    document.file.name,
                )
                continue
            name = _archive_name(document, used_names)
            used_names.add(name.casefold())
            archive.writestr(name, data)
    buffer.seek(0)
    return buffer
