"""Vault grid and detail pages (ticket 024, D-014: author mode only).

``tests/test_login_required.py`` skips routes with arguments (D-013): the anonymous redirection
of the detail page is tested explicitly here.
"""

import html
import io
import re
from pathlib import PurePosixPath
from urllib.parse import parse_qs, urlsplit

import pytest
from django.conf import settings
from django.core.files.storage import default_storage
from django.db import connection
from django.shortcuts import resolve_url
from django.template.defaultfilters import filesizeformat
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from PIL import Image

from accounts.services.visibility import READER_PREVIEW_SESSION_KEY
from documents.models import Document
from documents.services import files as files_service
from documents.services import thumbnails as thumbnails_service
from documents.services.thumbnails import thumbnail_name
from documents.tests.factories import DocumentFactory, DocumentTagFactory

pytestmark = pytest.mark.django_db

LIST_URL = "/documents/"
XSS = "<script>alert(1)</script>"
ESCAPED_XSS = "&lt;script&gt;alert(1)&lt;/script&gt;"


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(buffer, format="PNG")
    return buffer.getvalue()


def _detail_url(document) -> str:
    return reverse("documents:detail", kwargs={"slug": document.slug})


def _html(response) -> str:
    assert response.status_code == 200
    return response.content.decode()


def _item_slugs(page: str) -> list[str]:
    return re.findall(r'data-vault-item="([^"]+)"', page)


def _pagination_hrefs(page: str) -> list[str]:
    nav = re.search(r"<nav[^>]*data-vault-pagination[^>]*>(.*?)</nav>", page, re.S)
    assert nav, "pagination is missing"
    return [html.unescape(href) for href in re.findall(r'href="([^"]*)"', nav.group(1))]


@pytest.fixture
def preview_client(author_client):
    session = author_client.session
    session[READER_PREVIEW_SESSION_KEY] = True
    session.save()
    return author_client


@pytest.fixture
def document():
    return DocumentFactory(title="Carte fictive")


# --- Routes ------------------------------------------------------------------------------------


def test_routes_reverse_to_expected_paths():
    assert reverse("documents:list") == LIST_URL
    assert reverse("documents:detail", kwargs={"slug": "carte"}) == "/documents/carte/"


@pytest.mark.parametrize("title", ["Upload", "New", "File", "Thumbnail"])
def test_document_with_fixed_route_like_slug_shows_its_detail(author_client, title):
    document = DocumentFactory(title=title)
    assert document.slug == title.lower()

    page = _html(author_client.get(f"/documents/{document.slug}/"))

    assert f"data-document-title>{title}</h1>" in page


# --- Access ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("client_fixture", "status"),
    [("author_client", 200), ("reader_client", 403), ("preview_client", 403)],
)
def test_list_access_by_role(request, client_fixture, status):
    client = request.getfixturevalue(client_fixture)

    assert client.get(LIST_URL).status_code == status


@pytest.mark.parametrize(
    ("client_fixture", "status"),
    [("author_client", 200), ("reader_client", 403), ("preview_client", 403)],
)
def test_detail_access_by_role(request, client_fixture, status, document):
    client = request.getfixturevalue(client_fixture)

    assert client.get(_detail_url(document)).status_code == status


@pytest.mark.parametrize("client_fixture", ["reader_client", "preview_client"])
def test_reader_mode_gets_403_even_for_unknown_slug(request, client_fixture):
    client = request.getfixturevalue(client_fixture)

    assert client.get("/documents/inconnu/").status_code == 403


@pytest.mark.parametrize("client_fixture", ["reader_client", "preview_client"])
def test_reader_mode_never_sees_notes(request, client_fixture):
    client = request.getfixturevalue(client_fixture)
    document = DocumentFactory(notes="Note secrète fictive")

    for url in (LIST_URL, _detail_url(document)):
        assert "Note secrète" not in client.get(url).content.decode()


def test_anonymous_is_redirected_from_list(client):
    response = client.get(LIST_URL)

    assert response.status_code == 302
    assert response["Location"] == f"{resolve_url(settings.LOGIN_URL)}?next={LIST_URL}"


def test_anonymous_is_redirected_from_detail(client, document):
    url = _detail_url(document)

    response = client.get(url)

    assert response.status_code == 302
    assert response["Location"] == f"{resolve_url(settings.LOGIN_URL)}?next={url}"


def test_unknown_slug_is_404_for_author(author_client):
    assert author_client.get("/documents/inconnu/").status_code == 404


def test_post_is_not_allowed(author_client, document):
    assert author_client.post(LIST_URL).status_code == 405
    assert author_client.post(_detail_url(document)).status_code == 405


def test_head_is_allowed(author_client, document):
    assert author_client.head(LIST_URL).status_code == 200
    assert author_client.head(_detail_url(document)).status_code == 200


# --- Navigation bar ----------------------------------------------------------------------------


def _nav_link(page: str) -> str | None:
    link = re.search(r"<a[^>]*data-nav-documents[^>]*>Documents</a>", page, re.S)
    return link.group(0) if link else None


def test_navbar_link_is_active_on_vault_pages(author_client, document):
    for url in (LIST_URL, _detail_url(document)):
        link = _nav_link(_html(author_client.get(url)))
        assert link
        assert f'href="{LIST_URL}"' in link
        assert 'aria-current="page"' in link


def test_navbar_link_is_not_current_elsewhere(author_client):
    link = _nav_link(_html(author_client.get(reverse("home"))))

    assert link
    assert "aria-current" not in link
    assert "aria-disabled" not in link


@pytest.mark.parametrize("client_fixture", ["reader_client", "preview_client"])
def test_navbar_link_is_absent_in_reader_mode(request, client_fixture):
    page = _html(request.getfixturevalue(client_fixture).get(reverse("home")))

    assert _nav_link(page) is None
    assert f'href="{LIST_URL}"' not in page


# --- Grid and pagination -----------------------------------------------------------------------


def test_25_documents_give_24_then_1_in_model_order(author_client):
    DocumentFactory.create_batch(25)
    expected = list(Document.objects.values_list("slug", flat=True))

    first = _item_slugs(_html(author_client.get(LIST_URL)))
    second = _item_slugs(_html(author_client.get(LIST_URL, {"page": 2})))

    assert first == expected[:24]
    assert second == expected[24:]


@pytest.mark.parametrize("page_number", ["abc", "999", "0", "-1", ""])
def test_invalid_page_never_errors(author_client, page_number):
    DocumentFactory.create_batch(25)

    page = _html(author_client.get(LIST_URL, {"page": page_number}))

    assert _item_slugs(page)


def test_pagination_links_keep_query_and_every_tag(author_client):
    carte, croquis = DocumentTagFactory(name="Carte"), DocumentTagFactory(name="Croquis")
    for _ in range(26):
        DocumentFactory(title="Royaume fictif", tags=[carte, croquis])

    page = _html(author_client.get(LIST_URL, {"q": "royaume", "tag": [carte.slug, croquis.slug]}))
    (next_href,) = _pagination_hrefs(page)
    params = parse_qs(urlsplit(next_href).query)

    assert params == {"q": ["royaume"], "tag": [carte.slug, croquis.slug], "page": ["2"]}
    previous_page = _html(author_client.get(f"{LIST_URL}{next_href}"))
    assert len(_item_slugs(previous_page)) == 2
    (prev_href,) = _pagination_hrefs(previous_page)
    assert parse_qs(urlsplit(prev_href).query)["tag"] == [carte.slug, croquis.slug]


def test_single_page_has_no_pagination(author_client, document):
    assert "data-vault-pagination" not in _html(author_client.get(LIST_URL))


# --- Filter form -------------------------------------------------------------------------------


def test_two_tags_show_only_documents_with_both_once(author_client):
    carte, croquis = DocumentTagFactory(name="Carte"), DocumentTagFactory(name="Croquis")
    both = DocumentFactory(tags=[carte, croquis])
    DocumentFactory(tags=[carte])
    DocumentFactory(tags=[croquis])

    page = _html(author_client.get(LIST_URL, {"tag": [carte.slug, croquis.slug, carte.slug]}))

    assert _item_slugs(page) == [both.slug]


def test_unknown_tag_gives_no_result_with_200(author_client, document):
    response = author_client.get(LIST_URL, {"tag": "inconnue"})

    page = _html(response)
    assert _item_slugs(page) == []
    assert "data-vault-no-match" in page


def test_form_is_filled_with_current_values(author_client):
    carte, croquis = DocumentTagFactory(name="Carte"), DocumentTagFactory(name="Croquis")
    DocumentFactory(tags=[carte])

    page = _html(author_client.get(LIST_URL, {"q": " royaume ", "tag": carte.slug}))

    form = re.search(r"<form[^>]*data-vault-filters[^>]*>.*?</form>", page, re.S).group(0)
    assert 'method="get"' in form
    assert "hx-" not in form
    assert 'name="q" value="royaume"' in form
    assert re.search(rf'value="{carte.slug}"\s+checked', form)
    assert not re.search(rf'value="{croquis.slug}"\s+checked', form)
    assert re.search(rf'<a href="{LIST_URL}" data-vault-reset[^>]*>Réinitialiser</a>', form)


def test_search_through_view_finds_title_notes_and_tag(author_client):
    by_title = DocumentFactory(title="Épée du roi")
    by_notes = DocumentFactory(title="Note", notes="Une épée\nancienne")
    tag_a, tag_b = DocumentTagFactory(name="Épée longue"), DocumentTagFactory(name="Épée courte")
    by_tags = DocumentFactory(title="Croquis", tags=[tag_a, tag_b])
    DocumentFactory(title="Bouclier")

    slugs = _item_slugs(_html(author_client.get(LIST_URL, {"q": "épée"})))

    assert sorted(slugs) == sorted([by_title.slug, by_notes.slug, by_tags.slug])


@pytest.mark.parametrize("query", ["(", "[", ".*", "%"])
def test_special_characters_through_view(author_client, query):
    DocumentFactory(title="Sans rapport")
    match = DocumentFactory(title=f"Avec {query} dedans")

    assert _item_slugs(_html(author_client.get(LIST_URL, {"q": query}))) == [match.slug]


def test_filter_and_search_are_combined(author_client):
    carte = DocumentTagFactory(name="Carte")
    match = DocumentFactory(title="Royaume", tags=[carte])
    DocumentFactory(title="Royaume")
    DocumentFactory(title="Autre", tags=[carte])

    page = _html(author_client.get(LIST_URL, {"q": "royaume", "tag": carte.slug}))

    assert _item_slugs(page) == [match.slug]


def test_empty_vault_and_no_match_messages_differ(author_client):
    empty = _html(author_client.get(LIST_URL))
    assert "Le coffre est vide." in empty
    assert "Aucun document ne correspond" not in empty

    DocumentFactory(title="Royaume")
    no_match = _html(author_client.get(LIST_URL, {"q": "introuvable"}))
    assert "Aucun document ne correspond à la recherche." in no_match
    assert "Le coffre est vide." not in no_match


def test_blank_query_and_tags_are_ignored(author_client):
    DocumentFactory.create_batch(2)

    page = _html(author_client.get(LIST_URL, {"q": "   ", "tag": ["", ""]}))

    assert len(_item_slugs(page)) == 2


# --- Queries -----------------------------------------------------------------------------------


def test_query_count_does_not_depend_on_document_count(author_client):
    tags = [DocumentTagFactory(name=f"Étiquette {n}") for n in range(3)]
    counts = []
    for total in (2, 10):
        while Document.objects.count() < total:
            DocumentFactory(tags=tags)
        with CaptureQueriesContext(connection) as captured:
            page = _html(author_client.get(LIST_URL, {"tag": tags[0].slug}))
        assert len(_item_slugs(page)) == total
        counts.append(len(captured))

    assert counts[0] == counts[1]


# --- Previews ----------------------------------------------------------------------------------


def test_png_has_lazy_thumbnail(author_client):
    document = DocumentFactory(title="Image", file__filename="carte.png", file__data=_png_bytes())
    thumbnail = reverse("documents:thumbnail", kwargs={"slug": document.slug})

    for url in (LIST_URL, _detail_url(document)):
        page = _html(author_client.get(url))
        img = re.search(rf'<img src="{thumbnail}"[^>]*>', page)
        assert img
        assert 'loading="lazy"' in img.group(0)
        assert 'alt="Aperçu de Image"' in img.group(0)
        assert "onerror" not in img.group(0)


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("carte.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("carte.pdf", b"%PDF-1.4 fictif"),
        ("notes.txt", b"Texte fictif"),
        ("notes.md", b"# Titre fictif"),
    ],
)
def test_non_raster_files_have_a_badge_and_no_img(author_client, filename, data):
    document = DocumentFactory(file__filename=filename, file__data=data)
    extension = filename.rsplit(".", 1)[1]

    for url in (LIST_URL, _detail_url(document)):
        page = _html(author_client.get(url))
        assert "<img" not in page
        assert re.search(rf"<span data-file-badge[^>]*>{extension}</span>", page)


def test_pages_never_generate_thumbnails(author_client, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("get_or_create_thumbnail must not be called by vault pages")

    monkeypatch.setattr(thumbnails_service, "get_or_create_thumbnail", fail)
    monkeypatch.setattr(files_service, "get_or_create_thumbnail", fail)
    document = DocumentFactory(file__filename="carte.png", file__data=_png_bytes())

    _html(author_client.get(LIST_URL))
    _html(author_client.get(_detail_url(document)))

    assert not default_storage.exists(thumbnail_name(document.file.name))


# --- Detail ------------------------------------------------------------------------------------


def test_detail_shows_every_field(author_client, author_user):
    carte = DocumentTagFactory(name="Carte")
    document = DocumentFactory(
        title="Carte du royaume fictif",
        file__filename="carte.png",
        file__data=_png_bytes(),
        notes="Première ligne\nDeuxième ligne",
        tags=[carte],
        uploaded_by=author_user,
    )
    file_url = reverse("documents:file", kwargs={"slug": document.slug})

    page = _html(author_client.get(_detail_url(document)))

    assert "data-document-title>Carte du royaume fictif</h1>" in page
    tags = re.search(r"<ul[^>]*data-document-tags[^>]*>(.*?)</ul>", page, re.S).group(1)
    assert "Carte" in tags
    size = re.search(r"<dd data-document-size>(.*?)</dd>", page).group(1)
    assert size == filesizeformat(document.file_size_bytes)
    assert re.search(r"<dd data-document-type>PNG \(image/png\)</dd>", page)
    assert re.search(r'<dd data-document-date><time datetime="\d{4}-\d{2}-\d{2}T[^"]+">', page)
    assert "<dd data-document-uploader>author</dd>" in page
    assert "<p>Première ligne<br>Deuxième ligne</p>" in page
    assert f'href="{file_url}"' in page
    assert f'href="{file_url}?download=1"' in page


def test_detail_size_comes_from_stored_size(author_client):
    document = DocumentFactory(file__data=b"x" * 2048)
    assert document.file_size_bytes == 2048

    page = _html(author_client.get(_detail_url(document)))

    size = re.search(r"<dd data-document-size>(.*?)</dd>", page).group(1)
    assert size.startswith("2")


def test_detail_renders_when_file_vanished_from_storage(author_client):
    document = DocumentFactory(
        title="Disparu", file__filename="carte.png", file__data=_png_bytes(), notes="Note"
    )
    document.file.storage.delete(document.file.name)

    page = _html(author_client.get(_detail_url(document)))

    assert "data-document-title>Disparu</h1>" in page
    assert _html(author_client.get(LIST_URL))


def test_notes_are_only_on_the_detail_page(author_client):
    document = DocumentFactory(notes="Note fictive unique")

    assert "Note fictive unique" not in _html(author_client.get(LIST_URL))
    assert "Note fictive unique" in _html(author_client.get(_detail_url(document)))


# --- Escaping and leaks ------------------------------------------------------------------------


def test_script_in_title_tag_notes_and_query_is_escaped(author_client):
    tag = DocumentTagFactory(name=XSS)
    document = DocumentFactory(title=XSS, notes=XSS, tags=[tag])

    list_page = _html(author_client.get(LIST_URL))
    search_page = _html(author_client.get(LIST_URL, {"q": XSS}))
    detail_page = _html(author_client.get(_detail_url(document)))

    for page in (list_page, search_page, detail_page):
        assert XSS not in page
        assert ESCAPED_XSS in page
    assert f'name="q" value="{ESCAPED_XSS}"' in search_page


def test_pages_leak_no_storage_path_nor_media_url_nor_inline_script(author_client):
    document = DocumentFactory(file__filename="carte.png", file__data=_png_bytes())
    stem = PurePosixPath(document.file.name).stem

    for url in (LIST_URL, f"{LIST_URL}?q=fictif", _detail_url(document)):
        page = _html(author_client.get(url))
        assert stem not in page
        assert document.file.name not in page
        assert settings.MEDIA_URL not in page
        assert "thumbnails/" not in page
        assert re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", page) == []
        assert not re.search(r"\son[a-z]+=", page)
