import io
import zipfile

import pytest
from django.conf import settings
from django.contrib import admin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from unfold.admin import ModelAdmin

from accounts.tests.factories import UserFactory
from documents.admin import UploadOnlyFileWidget
from documents.models import Document, DocumentTag
from documents.tests.factories import DocumentFactory, DocumentTagFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_author(db):
    return UserFactory(username="staff-author", is_staff=True, is_superuser=True)


@pytest.fixture
def staff_author_client(client, staff_author):
    client.force_login(staff_author)
    return client


def _zip_action(client, documents):
    return client.post(
        reverse("admin:documents_document_changelist"),
        {
            "action": "download_zip_archive",
            admin.helpers.ACTION_CHECKBOX_NAME: [document.pk for document in documents],
        },
    )


@pytest.mark.parametrize("model", [Document, DocumentTag])
def test_models_use_unfold_admin(model):
    assert isinstance(admin.site._registry[model], ModelAdmin)


@pytest.mark.parametrize(
    "url_name",
    [
        "admin:documents_document_changelist",
        "admin:documents_document_add",
        "admin:documents_documenttag_changelist",
        "admin:documents_documenttag_add",
    ],
)
def test_admin_pages_render(staff_author_client, url_name):
    DocumentFactory(tags=[DocumentTagFactory()])

    assert staff_author_client.get(reverse(url_name)).status_code == 200


def test_document_form_hides_automatic_fields(staff_author_client):
    response = staff_author_client.get(reverse("admin:documents_document_add"))

    form = response.context["adminform"].form
    assert "uploaded_by" not in form.fields
    assert "file_size_bytes" not in form.fields
    assert "mime_type" not in form.fields
    assert not form.fields["slug"].required
    assert isinstance(form.fields["file"].widget, UploadOnlyFileWidget)


def test_create_document_sets_uploaded_by(staff_author_client, staff_author):
    tag = DocumentTagFactory()

    response = staff_author_client.post(
        reverse("admin:documents_document_add"),
        {
            "title": "Carte fictive",
            "slug": "",
            "file": SimpleUploadedFile("carte.png", b"fake-png"),
            "tags": [tag.pk],
            "notes": "",
        },
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    document = Document.objects.get()
    assert document.uploaded_by == staff_author
    assert document.slug == "carte-fictive"
    assert document.file_size_bytes == len(b"fake-png")
    assert document.mime_type == "image/png"
    assert list(document.tags.all()) == [tag]


def test_uploaded_by_is_kept_on_change(staff_author_client):
    original_uploader = UserFactory()
    document = DocumentFactory(uploaded_by=original_uploader, title="Ancien titre")

    response = staff_author_client.post(
        reverse("admin:documents_document_change", args=[document.pk]),
        {"title": "Nouveau titre", "slug": document.slug, "notes": ""},
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    document.refresh_from_db()
    assert document.title == "Nouveau titre"
    assert document.uploaded_by == original_uploader
    assert document.file  # The stored file is kept when no new file is sent.


def test_exe_upload_is_refused(staff_author_client):
    response = staff_author_client.post(
        reverse("admin:documents_document_add"),
        {"title": "Exécutable", "file": SimpleUploadedFile("outil.exe", b"MZ"), "notes": ""},
    )

    assert response.status_code == 200
    assert "file" in response.context["adminform"].form.errors
    assert not Document.objects.exists()


def test_change_page_has_no_media_url(staff_author_client):
    document = DocumentFactory(file__filename="plan.svg", file__data=b"<svg></svg>")

    response = staff_author_client.get(
        reverse("admin:documents_document_change", args=[document.pk])
    )

    html = response.content.decode()
    assert response.status_code == 200
    assert settings.MEDIA_URL not in html
    assert document.file.url not in html
    # The current file is still described, read-only and without a link.
    assert document.file.name in html
    assert "image/svg+xml" in html


def test_changelist_has_no_media_url(staff_author_client):
    DocumentFactory()

    html = staff_author_client.get(reverse("admin:documents_document_changelist")).content
    assert settings.MEDIA_URL not in html.decode()


def test_zip_action_returns_selected_documents_only(staff_author_client):
    first = DocumentFactory(slug="premier", file__data=b"un")
    second = DocumentFactory(slug="second", file__data=b"deux")
    DocumentFactory(slug="ignore")

    response = _zip_action(staff_author_client, [first, second])

    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"
    assert response["Content-Disposition"] == 'attachment; filename="documents.zip"'
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert sorted(archive.namelist()) == ["premier.txt", "second.txt"]
    assert archive.read("premier.txt") == b"un"
    assert archive.read("second.txt") == b"deux"


def test_zip_action_is_listed_in_french(staff_author_client):
    response = staff_author_client.get(reverse("admin:documents_document_changelist"))

    html = response.content.decode()
    assert "download_zip_archive" in html
    assert "archive ZIP" in html


def test_zip_action_requires_only_view_permission():
    action = admin.site._registry[Document].download_zip_archive

    assert action.allowed_permissions == ("view",)


def test_staff_reader_cannot_download_zip(client):
    client.force_login(UserFactory(reader=True, is_staff=True))
    document = DocumentFactory()

    response = _zip_action(client, [document])

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("admin:login"))
    assert response.get("Content-Type") != "application/zip"


def test_anonymous_cannot_download_zip(client):
    response = _zip_action(client, [DocumentFactory()])

    assert response.status_code == 302
    assert response.get("Content-Type") != "application/zip"
