"""Decide how a vault file is served (D-012, D-014).

Files are always looked up from a ``Document`` (itself found by slug), never from a path given by
the client. This module decides the disposition, the suggested file name, the content type and
the cache validator; views only wrap the opened file in a ``FileResponse``.

Nothing here builds a URL or uses ``MEDIA_URL``: ``media/`` is never exposed directly.
"""

from dataclasses import dataclass
from typing import IO

from django.core.files.storage import Storage, default_storage
from django.utils.crypto import salted_hmac

from documents.models import Document
from documents.services.thumbnails import RASTER_EXTENSIONS, get_or_create_thumbnail

FALLBACK_CONTENT_TYPE = "application/octet-stream"
THUMBNAIL_CONTENT_TYPE = "image/webp"

_ETAG_SALT = "documents.services.files.etag"


class FileUnavailable(Exception):
    """The requested file (or thumbnail) does not exist or cannot be produced."""


@dataclass(frozen=True)
class ServedFile:
    """Everything a view needs to answer with a stored file.

    ``storage_name`` is private: it must never reach a response header or a template.
    """

    storage: Storage
    storage_name: str
    filename: str
    content_type: str
    as_attachment: bool

    @property
    def etag(self) -> str:
        """Strong, quoted ETag derived from the storage name without revealing it.

        Replacing a document's file gives a new storage name, hence a new ETag.
        """
        digest = salted_hmac(_ETAG_SALT, self.storage_name, algorithm="sha256").hexdigest()
        return f'"{digest[:32]}"'

    def open(self) -> IO[bytes]:
        """Open the file for reading; raise :class:`FileUnavailable` if it vanished."""
        try:
            return self.storage.open(self.storage_name, "rb")
        except OSError as error:
            raise FileUnavailable(self.filename) from error


def get_original(document: Document, *, download: bool = False) -> ServedFile:
    """Describe the original file of ``document``.

    Only PNG, JPEG and WebP images are displayed inline; SVG (which may embed scripts), PDF, TXT
    and Markdown are always downloaded. ``download=True`` forces a download, nothing forces
    ``inline``. Raises :class:`FileUnavailable` if the document has no stored file.
    """
    if not document.file:
        raise FileUnavailable(document.slug)
    storage = document.file.storage
    name = document.file.name
    if not storage.exists(name):
        raise FileUnavailable(document.slug)
    extension = document.extension
    inline = extension in RASTER_EXTENSIONS and not download
    return ServedFile(
        storage=storage,
        storage_name=name,
        filename=f"{document.slug}.{extension}" if extension else document.slug,
        content_type=document.mime_type or FALLBACK_CONTENT_TYPE,
        as_attachment=not inline,
    )


def get_thumbnail(document: Document) -> ServedFile:
    """Describe the WebP thumbnail of ``document``, generating it if needed.

    Raises :class:`FileUnavailable` for SVG, non-image or undecodable documents.
    """
    name = get_or_create_thumbnail(document)
    if name is None:
        raise FileUnavailable(document.slug)
    return ServedFile(
        storage=default_storage,
        storage_name=name,
        filename=f"{document.slug}.webp",
        content_type=THUMBNAIL_CONTENT_TYPE,
        as_attachment=False,
    )
