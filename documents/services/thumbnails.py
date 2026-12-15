"""Regenerable WebP thumbnails of vault images (SPEC.md §1 and §11).

Thumbnails are a disposable cache stored on the default storage under
``thumbnails/<source path without extension>-<size>.webp``, outside ``documents/`` so the cache
can be purged without touching the originals. Their name derives from the source file name:
replacing a document's file gives a new ``<uuid8>`` and therefore a new thumbnail path, so no
date comparison is ever needed.

Nothing here builds a URL or serves a file (D-012): serving goes through the authenticated
route of tickets 023 / 090.
"""

import io
import logging
import posixpath
import re
import struct
import warnings
from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps

from documents.models import IMAGE_EXTENSIONS, Document

logger = logging.getLogger(__name__)

THUMBNAIL_SIZE = 320
THUMBNAIL_ROOT = "thumbnails"

# SVG is never rasterized: no renderer is shipped and an SVG may contain scripts.
RASTER_EXTENSIONS = IMAGE_EXTENSIONS - {"svg"}

# Pillow plugins allowed to decode a source file. Restricting them prevents a renamed file from
# reaching an exotic decoder (e.g. EPS, which shells out to Ghostscript).
_ALLOWED_FORMATS = ("PNG", "JPEG", "WEBP")

_THUMBNAIL_ERRORS = (
    OSError,  # Includes FileNotFoundError, UnidentifiedImageError and truncated images.
    # Pillow also lets these escape on malformed or unusual files:
    SyntaxError,  # Malformed EXIF block or PNG chunk.
    ValueError,  # Oversized compressed PNG text chunk, truncated header.
    TypeError,
    struct.error,
    Image.DecompressionBombError,
    Image.DecompressionBombWarning,  # Raised as an error by the warning filter below.
)


def thumbnail_name(source_name: str) -> str:
    """Return the storage name of the thumbnail of ``source_name``.

    ``documents/2026/12/ab12cd34.png`` → ``thumbnails/documents/2026/12/ab12cd34-320.webp``.
    """
    stem = PurePosixPath(source_name).with_suffix("")
    return f"{THUMBNAIL_ROOT}/{stem}-{THUMBNAIL_SIZE}.webp"


def _convert_mode(image: Image.Image) -> Image.Image:
    """Return ``image`` in a mode WebP can encode: ``RGBA`` if it has transparency, else ``RGB``."""
    if image.mode in ("RGB", "RGBA"):
        return image
    if image.mode in ("LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        return image.convert("RGBA")
    if image.mode.startswith("I;16"):
        # 16-bit grayscale: scale down to 8 bits first, a direct conversion would clip to white.
        image = image.convert("I").point(lambda value: value * (1 / 256), "L")
    return image.convert("RGB")


def _render_thumbnail(document: Document) -> bytes:
    """Decode the document's first frame and return it as WebP bytes, at most ``THUMBNAIL_SIZE``.

    Raises one of ``_THUMBNAIL_ERRORS`` when the file is missing, unreadable or too large.
    """
    with warnings.catch_warnings():
        # Between 1x and 2x MAX_IMAGE_PIXELS Pillow only warns: treat it as an error too.
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with (
            document.file.storage.open(document.file.name, "rb") as source,
            Image.open(source, formats=_ALLOWED_FORMATS) as image,
        ):
            # Animated WebP: Image.open is positioned on the first frame, only that one is used.
            image.load()
            thumbnail = ImageOps.exif_transpose(image)
            thumbnail = _convert_mode(thumbnail)
            thumbnail.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE))  # Never enlarges.
            output = io.BytesIO()
            # exif=b"" makes sure no EXIF block (GPS position, camera...) is copied.
            thumbnail.save(output, format="WEBP", exif=b"")
    return output.getvalue()


def get_or_create_thumbnail(document: Document) -> str | None:
    """Return the storage name of the document's thumbnail, generating it if it is missing.

    Returns ``None`` for documents without a file, non-image documents, SVG files, and files that
    cannot be decoded (a warning naming the slug is logged). An existing thumbnail is returned
    without opening the source file.
    """
    if not document.file or document.extension not in RASTER_EXTENSIONS:
        return None
    name = thumbnail_name(document.file.name)
    storage = default_storage
    if storage.exists(name):
        return name
    try:
        data = _render_thumbnail(document)
    except _THUMBNAIL_ERRORS as error:
        logger.warning(
            "Thumbnail of document %r not generated from %r: %s",
            document.slug,
            document.file.name,
            error,
        )
        return None
    saved_name = storage.save(name, ContentFile(data))
    if saved_name != name:
        # Another request created the thumbnail meanwhile: drop our duplicate, keep theirs.
        storage.delete(saved_name)
    return name


def delete_thumbnails(source_name: str) -> None:
    """Delete every ``<stem>-<size>.webp`` thumbnail of the original stored as ``source_name``.

    The original file is never touched. Does nothing if no thumbnail (or no directory) exists.
    """
    if not source_name:
        return
    stem = PurePosixPath(source_name).with_suffix("")
    directory = posixpath.normpath(posixpath.join(THUMBNAIL_ROOT, str(stem.parent)))
    pattern = re.compile(rf"{re.escape(stem.name)}-\d+\.webp")
    storage = default_storage
    try:
        _, files = storage.listdir(directory)
    except FileNotFoundError:
        return
    for file_name in files:
        if pattern.fullmatch(file_name):
            storage.delete(posixpath.join(directory, file_name))
