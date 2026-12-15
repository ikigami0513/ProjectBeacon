"""Vault upload page (ticket 025, D-015: author mode only, 50 MB)."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import resolve, reverse

from accounts.services.visibility import READER_PREVIEW_SESSION_KEY
from accounts.tests.factories import UserFactory
from documents.forms import DocumentUploadForm
from documents.models import Document
from documents.services import vault_write
from documents.tests.factories import DocumentFactory, DocumentTagFactory
from documents.views import vault_write as vault_write_views

pytestmark = pytest.mark.django_db

UPLOAD_URL = "/documents/new/upload/"
PRIVATE_NAME = "Jeanne-Fictive-passeport"
XSS = "<script>alert(1)</script>"
ESCAPED_XSS = "&lt;script&gt;alert(1)&lt;/script&gt;"


def _upload(name=f"{PRIVATE_NAME}.txt", data=b"Contenu fictif.\n"):
    return SimpleUploadedFile(name, data, content_type="text/plain")


def _payload(**overrides):
    payload = {"title": "Carte fictive", "file": _upload(), "notes": ""}
    payload.update(overrides)
    return {key: value for key, value in payload.items() if value is not None}


def _stored_files() -> list[Path]:
    root = Path(settings.MEDIA_ROOT)
    if not root.exists():
        return []
    return [path for path in root.rglob("*") if path.is_file()]


def _assert_nothing_created():
    assert not Document.objects.exists()
    assert _stored_files() == []


def _request(client, method: str):
    """``GET`` the upload page, or ``POST`` a valid payload to it."""
    if method == "post":
        return client.post(UPLOAD_URL, _payload())
    return client.get(UPLOAD_URL)


def _upload_form(page: str) -> str:
    """The upload form only: the navbar forms have their own CSRF token."""
    match = re.search(r"<form[^>]*data-vault-upload-form.*?</form>", page, re.S)
    assert match, "no upload form"
    return match.group(0)


def _field_errors(page: str, field: str) -> str:
    match = re.search(rf'<ul id="id_{field}_error"[^>]*>(.*?)</ul>', page, re.S)
    assert match, f"no error list for {field}"
    return match.group(1)


@pytest.fixture
def preview_client(author_client):
    session = author_client.session
    session[READER_PREVIEW_SESSION_KEY] = True
    session.save()
    return author_client


# --- Route and access --------------------------------------------------------------------------


def test_route_reverses_and_resolves():
    assert reverse("documents:upload") == UPLOAD_URL
    assert resolve(UPLOAD_URL).func is vault_write_views.vault_upload


def test_author_gets_the_form(author_client):
    response = author_client.get(UPLOAD_URL)

    assert response.status_code == 200
    form = _upload_form(response.content.decode())
    assert 'enctype="multipart/form-data"' in form
    assert 'name="csrfmiddlewaretoken"' in form
    for field in ("title", "file", "notes"):
        assert f'<label for="id_{field}"' in form
    assert "Taille maximale : 50 Mo." in form


def test_form_exposes_only_the_expected_fields():
    assert list(DocumentUploadForm().fields) == ["title", "file", "tags", "notes"]


def test_author_head_is_allowed(author_client):
    assert author_client.head(UPLOAD_URL).status_code == 200


@pytest.mark.parametrize("client_fixture", ["reader_client", "preview_client"])
@pytest.mark.parametrize("method", ["get", "post"])
def test_reader_mode_is_forbidden(request, client_fixture, method):
    response = _request(request.getfixturevalue(client_fixture), method)

    assert response.status_code == 403
    _assert_nothing_created()


@pytest.mark.parametrize("method", ["get", "post"])
def test_anonymous_is_redirected_to_login(client, method):
    response = _request(client, method)

    assert response.status_code == 302
    assert response["Location"] == redirect_to_login(UPLOAD_URL)["Location"]
    _assert_nothing_created()


def test_csrf_token_is_required(author_user):
    client = Client(enforce_csrf_checks=True)
    client.force_login(author_user)

    assert client.post(UPLOAD_URL, _payload()).status_code == 403
    _assert_nothing_created()

    token = client.get(UPLOAD_URL).cookies["csrftoken"].value
    response = client.post(UPLOAD_URL, _payload(csrfmiddlewaretoken=token))

    assert response.status_code == 302
    assert Document.objects.count() == 1


@pytest.mark.parametrize("method", ["put", "delete", "patch"])
def test_other_methods_are_not_allowed(author_client, method):
    assert getattr(author_client, method)(UPLOAD_URL).status_code == 405
    _assert_nothing_created()


@pytest.mark.parametrize("with_documents", [False, True], ids=["empty", "filled"])
def test_vault_list_links_to_upload(author_client, with_documents):
    if with_documents:
        DocumentFactory()

    page = author_client.get(reverse("documents:list")).content.decode()

    assert re.search(
        rf'<a href="{UPLOAD_URL}" data-vault-upload-link[^>]*>Ajouter un document</a>', page
    )


# --- Creation ----------------------------------------------------------------------------------


def test_valid_post_creates_document_and_redirects(author_client, author_user):
    tags = [DocumentTagFactory(name="Carte"), DocumentTagFactory(name="Concept")]
    DocumentTagFactory(name="Inutilisée")

    response = author_client.post(
        UPLOAD_URL,
        _payload(notes="Note fictive.", tags=[tag.pk for tag in tags]),
        follow=True,
    )

    document = Document.objects.get()
    assert response.redirect_chain == [(reverse("documents:detail", args=[document.slug]), 302)]
    assert document.title == "Carte fictive"
    assert set(document.tags.all()) == set(tags)
    assert document.notes == "Note fictive."
    assert document.file_size_bytes == len(b"Contenu fictif.\n")
    assert document.mime_type == "text/plain"
    assert document.uploaded_by == author_user
    page = response.content.decode()
    assert "Document ajouté." in page
    assert PRIVATE_NAME not in page
    assert PRIVATE_NAME.lower() not in document.file.name.lower()
    assert PRIVATE_NAME.lower() not in document.slug


def test_client_uploaded_by_and_slug_are_ignored(author_client, author_user):
    other = UserFactory(username="autre")

    author_client.post(UPLOAD_URL, _payload(uploaded_by=other.pk, slug="force"))

    document = Document.objects.get()
    assert document.uploaded_by == author_user
    assert document.slug == "carte-fictive"


def test_same_title_gives_distinct_slugs(author_client):
    author_client.post(UPLOAD_URL, _payload())
    author_client.post(UPLOAD_URL, _payload())

    assert sorted(Document.objects.values_list("slug", flat=True)) == [
        "carte-fictive",
        "carte-fictive-2",
    ]


def test_long_original_name_is_accepted(author_client):
    response = author_client.post(UPLOAD_URL, _payload(file=_upload(name=f"{'a' * 150}.txt")))

    assert response.status_code == 302
    assert len(Document.objects.get().file.name) < 100


@pytest.mark.parametrize("slug", ["new", "upload"])
def test_documents_with_reserved_looking_slugs_stay_reachable(author_client, slug):
    document = DocumentFactory(title=f"Titre {slug}")
    Document.objects.filter(pk=document.pk).update(slug=slug)

    response = author_client.get(f"/documents/{slug}/")

    assert response.status_code == 200
    assert f"Titre {slug}" in response.content.decode()


# --- Errors ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        pytest.param({"title": ""}, "title", "Le titre est obligatoire.", id="empty-title"),
        pytest.param({"title": "   "}, "title", "Le titre est obligatoire.", id="blank-title"),
        pytest.param({"file": None}, "file", "Choisissez un fichier.", id="no-file"),
        pytest.param(
            {"file": _upload(data=b"")}, "file", "Le fichier envoyé est vide.", id="empty-file"
        ),
        pytest.param({"file": _upload(name="outil.exe")}, "file", "exe", id="exe"),
        pytest.param({"file": _upload(name="page.html")}, "file", "html", id="html"),
        pytest.param({"tags": [999999]}, "tags", "Une des étiquettes choisies n", id="unknown-tag"),
        pytest.param({"tags": ["abc"]}, "tags", "Une des étiquettes choisies n", id="invalid-tag"),
    ],
)
def test_invalid_post_redisplays_form(author_client, overrides, field, message):
    # SimpleUploadedFile objects are consumed by a request: rebuild them for each run.
    if overrides.get("file") is not None:
        source = overrides["file"]
        source.seek(0)
        overrides = {**overrides, "file": _upload(name=source.name, data=source.read())}

    response = author_client.post(UPLOAD_URL, _payload(notes="Note conservée", **overrides))

    assert response.status_code == 200
    page = response.content.decode()
    assert message in _field_errors(page, field)
    assert "data-form-errors" in page
    assert PRIVATE_NAME not in page
    assert "Note conservée" in page
    _assert_nothing_created()


def test_errors_are_linked_to_their_field(author_client):
    response = author_client.post(UPLOAD_URL, _payload(title="", tags=[999999]))

    page = response.content.decode()
    title_input = re.search(r'<input[^>]*name="title"[^>]*>', page).group(0)
    assert 'aria-invalid="true"' in title_input
    assert 'aria-describedby="id_title_helptext id_title_error"' in title_input
    assert re.search(r'<fieldset aria-describedby="id_tags_helptext id_tags_error"', page)


def test_size_limit(author_client, monkeypatch):
    monkeypatch.setattr(vault_write, "MAX_UPLOAD_SIZE_BYTES", 16)

    response = author_client.post(UPLOAD_URL, _payload(file=_upload(data=b"x" * 17)))

    assert response.status_code == 200
    page = response.content.decode()
    assert "16 octets" in _field_errors(page, "file")
    assert "Taille maximale : 16 octets." in page
    _assert_nothing_created()

    response = author_client.post(UPLOAD_URL, _payload(file=_upload(data=b"x" * 16)))

    assert response.status_code == 302
    assert Document.objects.get().file_size_bytes == 16


def test_script_is_escaped_when_redisplayed(author_client):
    response = author_client.post(UPLOAD_URL, _payload(title=XSS, notes=XSS, file=None))

    page = response.content.decode()
    assert response.status_code == 200
    assert XSS not in page
    assert page.count(ESCAPED_XSS) == 2
    _assert_nothing_created()


def test_markup_in_file_extension_is_escaped_in_the_error(author_client):
    """The extension error quotes a part of the client's file name."""
    markup = "<img src=x onerror=alert(1)>"

    response = author_client.post(UPLOAD_URL, _payload(file=_upload(name=f"fictif.{markup}")))

    page = response.content.decode()
    assert "&lt;img src=x onerror=alert(1)&gt;" in _field_errors(page, "file")
    assert markup not in page
    _assert_nothing_created()


def test_markup_in_tag_name_is_escaped(author_client):
    DocumentTagFactory(name=XSS)

    page = author_client.get(UPLOAD_URL).content.decode()

    assert XSS not in page
    assert ESCAPED_XSS in _upload_form(page)


def test_service_validation_error_is_shown_on_the_form(author_client, monkeypatch):
    def failing_create(**kwargs):
        raise ValidationError(f"Erreur fictive du service. {XSS}")

    monkeypatch.setattr(vault_write_views, "create_document", failing_create)

    response = author_client.post(UPLOAD_URL, _payload())

    assert response.status_code == 200
    page = response.content.decode()
    assert f"Erreur fictive du service. {ESCAPED_XSS}" in page
    assert XSS not in page
    _assert_nothing_created()


def test_upload_page_has_no_inline_javascript(author_client):
    page = author_client.get(UPLOAD_URL).content.decode()
    form = _upload_form(page)

    assert "<script" not in form
    assert not re.search(r"\son[a-z]+=", form)
