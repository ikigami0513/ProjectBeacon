"""ZIP download of the vault grid selection (ticket 026, D-014 / D-015: author mode only)."""

import io
import re
import zipfile

import pytest
from django.contrib.auth.views import redirect_to_login
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse

from accounts.services.visibility import READER_PREVIEW_SESSION_KEY
from documents.models import Document
from documents.services import selection as selection_service
from documents.tests.factories import DocumentFactory, DocumentTagFactory
from documents.views import selection as selection_views

pytestmark = pytest.mark.django_db

ZIP_URL = "/documents/selection/zip/"
LIST_URL = "/documents/"
XSS = '<script>alert(1)</script> "cité"'
ESCAPED_XSS = "&lt;script&gt;alert(1)&lt;/script&gt; &quot;cité&quot;"


@pytest.fixture
def preview_client(author_client):
    session = author_client.session
    session[READER_PREVIEW_SESSION_KEY] = True
    session.save()
    return author_client


@pytest.fixture
def document():
    return DocumentFactory(slug="carte", file__data=b"carte fictive")


def _archive(response) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))


def _messages(response) -> list[str]:
    return [str(message) for message in response.context["messages"]]


def _selection_form(page: str) -> str:
    """The ZIP form only: the navbar forms have their own CSRF token."""
    match = re.search(r"<form[^>]*data-vault-selection-form.*?</form>", page, re.S)
    assert match, "no selection form"
    return match.group(0)


# --- Route and access --------------------------------------------------------------------------


def test_route_reverses_and_resolves():
    assert reverse("documents:selection_zip") == ZIP_URL
    assert resolve(ZIP_URL).func is selection_views.selection_zip


def test_document_slugged_selection_keeps_its_detail_page(author_client):
    document = DocumentFactory(title="Selection")
    assert document.slug == "selection"

    response = author_client.get("/documents/selection/")

    assert response.status_code == 200
    assert "data-document-title>Selection</h1>" in response.content.decode()


@pytest.mark.parametrize(
    ("client_fixture", "status"),
    [("author_client", 200), ("reader_client", 403), ("preview_client", 403)],
)
def test_post_access_by_role(request, client_fixture, status, document):
    response = request.getfixturevalue(client_fixture).post(ZIP_URL, {"document": "carte"})

    assert response.status_code == status
    assert (response.get("Content-Type") == "application/zip") is (status == 200)


@pytest.mark.parametrize("client_fixture", ["author_client", "reader_client", "preview_client"])
def test_get_is_not_allowed(request, client_fixture, document):
    response = request.getfixturevalue(client_fixture).get(ZIP_URL, {"document": "carte"})

    assert response.status_code == 405


def test_anonymous_is_redirected_to_login(client, document):
    response = client.post(ZIP_URL, {"document": "carte"})

    assert response.status_code == 302
    assert response["Location"] == redirect_to_login(ZIP_URL)["Location"]


def test_csrf_token_is_required(author_user, document):
    client = Client(enforce_csrf_checks=True)
    client.force_login(author_user)

    assert client.post(ZIP_URL, {"document": "carte"}).status_code == 403

    token = client.get(LIST_URL).cookies["csrftoken"].value
    response = client.post(ZIP_URL, {"document": "carte", "csrfmiddlewaretoken": token})

    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"


# --- Response ----------------------------------------------------------------------------------


def test_archive_holds_exactly_the_checked_documents(author_client):
    DocumentFactory(slug="premier", file__data=b"un")
    DocumentFactory(slug="second", file__filename="note.md", file__data=b"deux")
    ignored = DocumentFactory(slug="ignore")

    response = author_client.post(
        ZIP_URL, {"document": ["premier", "second", "premier", "", "inconnu"]}
    )

    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"
    assert response["Content-Disposition"] == 'attachment; filename="documents.zip"'
    assert response["Cache-Control"] == "private, no-store"
    archive = _archive(response)
    assert sorted(archive.namelist()) == ["premier.txt", "second.md"]
    assert archive.read("premier.txt") == b"un"
    assert archive.read("second.md") == b"deux"
    for name in archive.namelist():
        assert "/" not in name
        assert ignored.file.name not in name


def test_response_streams_the_buffer(author_client, document):
    response = author_client.post(ZIP_URL, {"document": "carte"})

    assert response.streaming
    assert _archive(response).namelist() == ["carte.txt"]


def test_missing_file_is_skipped(author_client, document):
    vanished = DocumentFactory(slug="disparu")
    vanished.file.storage.delete(vanished.file.name)

    response = author_client.post(ZIP_URL, {"document": ["carte", "disparu"]})

    assert response.status_code == 200
    assert _archive(response).namelist() == ["carte.txt"]


@pytest.mark.parametrize(
    "payload", [{}, {"document": ""}, {"document": ["inconnu", "autre"]}], ids=str
)
def test_empty_selection_redirects_with_message(author_client, document, payload):
    response = author_client.post(ZIP_URL, payload, follow=True)

    assert response.redirect_chain == [(LIST_URL, 302)]
    assert _messages(response) == ["Aucun document sélectionné."]


def test_oversized_selection_redirects_without_building(author_client, document, monkeypatch):
    Document.objects.filter(pk=document.pk).update(
        file_size_bytes=selection_service.MAX_SELECTION_SIZE_BYTES + 1
    )
    calls = []
    monkeypatch.setattr(selection_service, "build_documents_zip", lambda documents: calls.append(1))

    response = author_client.post(ZIP_URL, {"document": "carte"}, follow=True)

    assert response.redirect_chain == [(LIST_URL, 302)]
    assert _messages(response) == [
        "La sélection dépasse la taille maximale d'une archive (200 Mo)."
    ]
    assert calls == []


def test_selection_at_the_limit_is_accepted(author_client, document):
    Document.objects.filter(pk=document.pk).update(
        file_size_bytes=selection_service.MAX_SELECTION_SIZE_BYTES
    )

    response = author_client.post(ZIP_URL, {"document": "carte"})

    assert response.status_code == 200
    assert _archive(response).namelist() == ["carte.txt"]


# --- Grid --------------------------------------------------------------------------------------


def test_grid_has_one_labelled_checkbox_per_document(author_client):
    DocumentFactory(slug="premier", title="Premier fictif")
    DocumentFactory(slug="second", title="Second fictif")

    page = author_client.get(LIST_URL).content.decode()

    checkboxes = re.findall(r'<input type="checkbox" name="document"[^>]*>', page)
    assert len(checkboxes) == 2
    for checkbox in checkboxes:
        assert 'form="vault-selection"' in checkbox
    for slug, title in (("premier", "Premier fictif"), ("second", "Second fictif")):
        label = re.search(
            rf'<label[^>]*data-vault-select>\s*<input[^>]*value="{slug}"[^>]*>(.*?)</label>',
            page,
            re.S,
        )
        assert label, slug
        assert title in label.group(1)


def test_selection_form_is_a_separate_csrf_protected_post_form(author_client, document):
    page = author_client.get(LIST_URL).content.decode()

    form = _selection_form(page)
    assert 'method="post"' in form
    assert f'action="{ZIP_URL}"' in form
    assert 'id="vault-selection"' in form
    assert 'name="csrfmiddlewaretoken"' in form
    filters = re.search(r"<form[^>]*data-vault-filters.*?</form>", page, re.S).group(0)
    assert "vault-selection" not in filters
    assert 'name="document"' not in filters


def test_no_selection_form_on_an_empty_vault(author_client):
    page = author_client.get(LIST_URL).content.decode()

    assert "data-vault-selection-form" not in page
    assert "data-vault-upload-link" in page


def test_no_checkbox_inside_a_link(author_client):
    DocumentFactory(slug="premier")
    DocumentFactory(slug="second")

    page = author_client.get(LIST_URL).content.decode()

    links = re.findall(r"<a\b.*?</a>", page, re.S)
    assert links
    for link in links:
        assert "<input" not in link
        assert "<label" not in link


def test_title_is_escaped_in_the_checkbox_label(author_client):
    DocumentFactory(slug="piege", title=XSS)

    page = author_client.get(LIST_URL).content.decode()

    label = re.search(r"<label[^>]*data-vault-select>(.*?)</label>", page, re.S).group(1)
    assert XSS not in label
    assert ESCAPED_XSS in label


def test_grid_still_filters_searches_paginates_and_links_to_upload(author_client):
    tag = DocumentTagFactory(name="Carte")
    for number in range(25):
        DocumentFactory(title=f"Carte fictive {number}", tags=[tag])
    DocumentFactory(title="Hors filtre")

    page = author_client.get(LIST_URL, {"tag": tag.slug, "q": "carte"}).content.decode()

    assert len(re.findall(r'name="document"', page)) == 24
    assert "data-vault-pagination" in page
    assert "Hors filtre" not in page
    assert "data-vault-upload-link" in page
    page_two = author_client.get(
        LIST_URL, {"tag": tag.slug, "q": "carte", "page": 2}
    ).content.decode()
    assert len(re.findall(r'name="document"', page_two)) == 1


def test_grid_query_count_does_not_depend_on_document_count(author_client):
    tags = [DocumentTagFactory(name=f"Étiquette {n}") for n in range(3)]
    counts = []
    for total in (2, 10):
        while Document.objects.count() < total:
            DocumentFactory(tags=tags)
        with CaptureQueriesContext(connection) as captured:
            page = author_client.get(LIST_URL).content.decode()
        assert len(re.findall(r'name="document"', page)) == total
        counts.append(len(captured))

    assert counts[0] == counts[1]
