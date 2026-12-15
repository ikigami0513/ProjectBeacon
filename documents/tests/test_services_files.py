import io

import pytest
from django.core.files.base import ContentFile
from PIL import Image

from documents.services.files import (
    FALLBACK_CONTENT_TYPE,
    FileUnavailable,
    get_original,
    get_thumbnail,
)
from documents.tests.factories import DocumentFactory

pytestmark = pytest.mark.django_db


def _png_bytes(size=(640, 480), color="red") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def _document(filename: str, data: bytes = b"fictif", **kwargs):
    return DocumentFactory(file__filename=filename, file__data=data, **kwargs)


# --- Original ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "content_type", "as_attachment"),
    [
        ("carte.png", "image/png", False),
        ("carte.jpg", "image/jpeg", False),
        ("carte.jpeg", "image/jpeg", False),
        ("carte.webp", "image/webp", False),
        ("carte.svg", "image/svg+xml", True),
        ("carte.pdf", "application/pdf", True),
        ("notes.txt", "text/plain", True),
        ("notes.md", "text/markdown", True),
    ],
)
def test_original_disposition_and_content_type(filename, content_type, as_attachment):
    document = _document(filename, title="Carte fictive")

    served = get_original(document)

    assert served.content_type == content_type
    assert served.as_attachment is as_attachment
    extension = filename.rsplit(".", 1)[1]
    assert served.filename == f"carte-fictive.{extension}"


@pytest.mark.parametrize("filename", ["carte.png", "carte.svg", "carte.pdf"])
def test_download_always_gives_an_attachment(filename):
    assert get_original(_document(filename), download=True).as_attachment is True


def test_filename_never_contains_the_storage_path():
    document = _document("carte.png")

    served = get_original(document)

    assert served.filename == f"{document.slug}.png"
    assert "/" not in served.filename
    assert document.file.name.rsplit("/", 1)[1] not in served.filename


def test_empty_mime_type_falls_back_to_octet_stream():
    document = _document("carte.png")
    document.mime_type = ""

    assert get_original(document).content_type == FALLBACK_CONTENT_TYPE


def test_missing_stored_file_is_unavailable():
    document = _document("carte.png")
    document.file.storage.delete(document.file.name)

    with pytest.raises(FileUnavailable):
        get_original(document)


def test_document_without_file_is_unavailable():
    document = _document("carte.png")
    document.file = None

    with pytest.raises(FileUnavailable):
        get_original(document)


def test_open_returns_the_original_bytes():
    data = _png_bytes()
    document = _document("carte.png", data)

    with get_original(document).open() as handle:
        assert handle.read() == data


def test_open_raises_when_the_file_vanished_after_lookup():
    document = _document("carte.png")
    served = get_original(document)
    document.file.storage.delete(document.file.name)

    with pytest.raises(FileUnavailable):
        served.open()


# --- ETag --------------------------------------------------------------------------------------


def test_etag_is_quoted_stable_and_hides_the_storage_name():
    document = _document("carte.png")

    etag = get_original(document).etag

    assert etag == get_original(document).etag
    assert etag.startswith('"')
    assert etag.endswith('"')
    stem = document.file.name.rsplit("/", 1)[1].split(".")[0]
    assert stem not in etag
    assert "documents" not in etag


def test_etag_changes_when_the_file_is_replaced():
    document = _document("carte.png")
    old_etag = get_original(document).etag

    document.file.save("autre.png", ContentFile(_png_bytes(color="blue")))

    assert get_original(document).etag != old_etag


# --- Thumbnail ---------------------------------------------------------------------------------


def test_thumbnail_is_an_inline_webp():
    document = _document("carte.png", _png_bytes())

    served = get_thumbnail(document)

    assert served.content_type == "image/webp"
    assert served.as_attachment is False
    assert served.filename == f"{document.slug}.webp"
    with served.open() as handle:
        image = Image.open(io.BytesIO(handle.read()))
        assert image.format == "WEBP"


def test_thumbnail_etag_differs_from_original_etag():
    document = _document("carte.png", _png_bytes())

    assert get_thumbnail(document).etag != get_original(document).etag


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("carte.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("carte.pdf", b"%PDF-1.4 fictif"),
        ("carte.png", b"not an image"),
    ],
)
def test_thumbnail_unavailable_for_svg_pdf_and_corrupted_images(filename, data):
    with pytest.raises(FileUnavailable):
        get_thumbnail(_document(filename, data))
