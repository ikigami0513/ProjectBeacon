"""Authenticated vault file routes (D-012, D-014).

``tests/test_login_required.py`` skips routes with arguments (D-013): the anonymous redirection
of both routes is tested explicitly here.
"""

import importlib
import io
from pathlib import PurePosixPath

import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.shortcuts import resolve_url
from django.urls import NoReverseMatch, Resolver404, resolve, reverse
from PIL import Image

from accounts.services.visibility import READER_PREVIEW_SESSION_KEY
from documents.tests.factories import DocumentFactory

pytestmark = pytest.mark.django_db

ROUTES = ("documents:file", "documents:thumbnail")


def _png_bytes(size=(640, 480), color="red") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def _document(filename: str = "carte.png", data: bytes | None = None, **kwargs):
    if data is None:
        data = _png_bytes()
    return DocumentFactory(file__filename=filename, file__data=data, **kwargs)


def _url(route: str, document) -> str:
    return reverse(route, kwargs={"slug": document.slug})


def _body(response) -> bytes:
    content = b"".join(response.streaming_content)
    response.close()
    return content


@pytest.fixture
def preview_client(author_client):
    session = author_client.session
    session[READER_PREVIEW_SESSION_KEY] = True
    session.save()
    return author_client


# --- Original: content, type, disposition ------------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "content_type", "disposition"),
    [
        ("carte.png", "image/png", "inline"),
        ("carte.jpg", "image/jpeg", "inline"),
        ("carte.webp", "image/webp", "inline"),
        ("carte.svg", "image/svg+xml", "attachment"),
        ("carte.pdf", "application/pdf", "attachment"),
        ("notes.txt", "text/plain", "attachment"),
        ("notes.md", "text/markdown", "attachment"),
    ],
)
def test_original_is_returned_unchanged_with_expected_headers(
    author_client, filename, content_type, disposition
):
    data = b"Contenu fictif \xc3\xa9\x00\xff"
    document = _document(filename, data, title="Carte fictive")

    response = author_client.get(_url("documents:file", document))

    assert response.status_code == 200
    assert _body(response) == data
    assert response["Content-Type"] == content_type
    extension = filename.rsplit(".", 1)[1]
    assert response["Content-Disposition"] == f'{disposition}; filename="carte-fictive.{extension}"'
    assert response["X-Content-Type-Options"] == "nosniff"


def test_download_parameter_forces_attachment_for_png(author_client):
    document = _document("carte.png")

    response = author_client.get(_url("documents:file", document), {"download": "1"})

    assert response["Content-Disposition"].startswith("attachment;")
    _body(response)


@pytest.mark.parametrize("query", [{}, {"download": "1"}, {"download": "0"}, {"inline": "1"}])
def test_svg_is_always_an_attachment(author_client, query):
    document = _document("carte.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>")

    response = author_client.get(_url("documents:file", document), query)

    assert response["Content-Disposition"].startswith("attachment;")
    _body(response)


@pytest.mark.parametrize("value", ["0", "true", ""])
def test_other_download_values_keep_png_inline(author_client, value):
    document = _document("carte.png")

    response = author_client.get(_url("documents:file", document), {"download": value})

    assert response["Content-Disposition"].startswith("inline;")
    _body(response)


def test_head_request_is_allowed(author_client):
    document = _document("carte.png")

    response = author_client.head(_url("documents:file", document))

    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    response.close()


# --- Thumbnail ---------------------------------------------------------------------------------


def test_thumbnail_of_png_is_a_readable_webp(author_client):
    document = _document("carte.png", _png_bytes(size=(1000, 500)))

    response = author_client.get(_url("documents:thumbnail", document))

    assert response.status_code == 200
    assert response["Content-Type"] == "image/webp"
    assert response["Content-Disposition"] == f'inline; filename="{document.slug}.webp"'
    assert response["X-Content-Type-Options"] == "nosniff"
    image = Image.open(io.BytesIO(_body(response)))
    image.load()
    assert image.format == "WEBP"
    assert max(image.size) == 320


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("carte.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("carte.pdf", b"%PDF-1.4 fictif"),
        ("carte.png", b"not an image at all"),
    ],
)
def test_thumbnail_is_404_for_svg_pdf_and_corrupted_image(author_client, filename, data):
    document = _document(filename, data)

    assert author_client.get(_url("documents:thumbnail", document)).status_code == 404


# --- Roles and anonymous users -----------------------------------------------------------------


@pytest.mark.parametrize("client_fixture", ["author_client", "reader_client", "preview_client"])
@pytest.mark.parametrize("route", ROUTES)
def test_every_role_gets_the_same_response(request, client_fixture, route):
    client = request.getfixturevalue(client_fixture)
    data = _png_bytes()
    document = _document("carte.png", data, notes="Note secrète fictive")

    response = client.get(_url(route, document))

    assert response.status_code == 200
    body = _body(response)
    if route == "documents:file":
        assert body == data
    else:
        assert body.startswith(b"RIFF")
    assert b"Note secr" not in body
    assert all("Note secr" not in value for value in response.headers.values())


@pytest.mark.parametrize("route", ROUTES)
def test_reader_preview_response_matches_author_response(author_client, preview_client, route):
    # preview_client is author_client with the preview flag: compare against a fresh request.
    document = _document("carte.png")
    url = _url(route, document)

    preview = preview_client.get(url)
    preview_body = _body(preview)
    session = preview_client.session
    session.pop(READER_PREVIEW_SESSION_KEY)
    session.save()
    author = author_client.get(url)

    assert _body(author) == preview_body
    assert author["Content-Disposition"] == preview["Content-Disposition"]
    assert author["ETag"] == preview["ETag"]


@pytest.mark.parametrize("route", ROUTES)
def test_anonymous_user_is_redirected_to_login(client, route):
    document = _document("carte.png")
    url = _url(route, document)

    response = client.get(url)

    assert response.status_code == 302
    assert response["Location"] == f"{resolve_url(settings.LOGIN_URL)}?next={url}"


# --- Errors ------------------------------------------------------------------------------------


@pytest.mark.parametrize("route", ROUTES)
def test_post_is_not_allowed(author_client, route):
    document = _document("carte.png")

    assert author_client.post(_url(route, document)).status_code == 405


@pytest.mark.parametrize("route", ROUTES)
def test_unknown_slug_is_404(author_client, route):
    url = reverse(route, kwargs={"slug": "inconnu"})

    assert author_client.get(url).status_code == 404


def test_file_deleted_from_storage_is_404(author_client):
    document = _document("carte.png")
    document.file.storage.delete(document.file.name)

    assert author_client.get(_url("documents:file", document)).status_code == 404


def test_thumbnail_of_deleted_original_is_404(author_client):
    document = _document("carte.png")
    document.file.storage.delete(document.file.name)

    assert author_client.get(_url("documents:thumbnail", document)).status_code == 404


def test_slug_route_rejects_paths():
    with pytest.raises(NoReverseMatch):
        reverse("documents:file", kwargs={"slug": "../config/settings"})
    with pytest.raises(Resolver404):
        resolve("/documents/documents/2026/12/ab12cd34.png/file/")


# --- Cache validation --------------------------------------------------------------------------


@pytest.mark.parametrize("route", ROUTES)
def test_cache_headers(author_client, route):
    document = _document("carte.png")

    response = author_client.get(_url(route, document))

    assert response["Cache-Control"] == "private, no-cache"
    assert "max-age" not in response["Cache-Control"]
    assert response["ETag"].startswith('"')
    _body(response)


@pytest.mark.parametrize("route", ROUTES)
def test_matching_if_none_match_gives_304(author_client, route):
    document = _document("carte.png")
    url = _url(route, document)
    first = author_client.get(url)
    etag = first["ETag"]
    _body(first)

    response = author_client.get(url, headers={"if-none-match": etag})

    assert response.status_code == 304
    assert response["ETag"] == etag
    assert response["Cache-Control"] == "private, no-cache"


@pytest.mark.parametrize("route", ROUTES)
def test_old_etag_after_file_replacement_gives_new_content(author_client, route):
    document = _document("carte.png", _png_bytes(color="red"))
    url = _url(route, document)
    first = author_client.get(url)
    old_etag, old_body = first["ETag"], _body(first)

    new_data = _png_bytes(color="blue")
    document.file.save("remplacement.png", ContentFile(new_data))
    response = author_client.get(url, headers={"if-none-match": old_etag})

    assert response.status_code == 200
    assert response["ETag"] != old_etag
    body = _body(response)
    assert body != old_body
    if route == "documents:file":
        assert body == new_data


# --- No storage path, no MEDIA_URL -------------------------------------------------------------


@pytest.mark.parametrize("route", ROUTES)
def test_no_header_contains_the_storage_path(author_client, route):
    document = _document("carte.png")
    stem = PurePosixPath(document.file.name).stem

    response = author_client.get(_url(route, document))
    _body(response)

    for name, value in response.headers.items():
        assert stem not in value, name
        assert "documents/" not in value, name
        assert "thumbnails" not in value, name


def test_media_url_is_not_served(author_client):
    document = _document("carte.png")

    response = author_client.get(f"/{settings.MEDIA_URL}{document.file.name}")

    assert response.status_code == 404


def test_no_route_serves_media_url_even_in_debug(settings):
    # The test settings run with DEBUG=False, where static() is a no-op: rebuild the root URLconf
    # with DEBUG=True to prove no MEDIA_URL route is added in development either.
    import config.urls

    settings.DEBUG = True
    try:
        importlib.reload(config.urls)
        prefixes = [str(pattern.pattern) for pattern in config.urls.urlpatterns]
    finally:
        settings.DEBUG = False
        importlib.reload(config.urls)

    assert not any(prefix.startswith(settings.MEDIA_URL.lstrip("/")) for prefix in prefixes)
    assert not any("media" in prefix for prefix in prefixes)
