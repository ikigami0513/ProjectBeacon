"""Deletion of unreferenced stored files and thumbnails (ticket 026, D-015)."""

import io
import logging

import pytest
from django.contrib import admin
from django.core import serializers
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.urls import reverse
from PIL import Image

from accounts.tests.factories import UserFactory
from documents.models import Document
from documents.services import cleanup
from documents.services.thumbnails import get_or_create_thumbnail
from documents.services.vault_write import create_document
from documents.tests.factories import DocumentFactory

pytestmark = pytest.mark.django_db


def _png_bytes(color: str = "red") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _image_document(**kwargs) -> tuple[Document, str]:
    """A PNG document whose thumbnail is already generated; returns it and the thumbnail name."""
    document = DocumentFactory(file__filename="carte.png", file__data=_png_bytes(), **kwargs)
    thumbnail = get_or_create_thumbnail(document)
    assert thumbnail
    assert default_storage.exists(thumbnail)
    return document, thumbnail


def _exists(name: str) -> bool:
    return default_storage.exists(name)


@pytest.fixture
def staff_author_client(client):
    client.force_login(UserFactory(username="staff-author", is_staff=True, is_superuser=True))
    return client


# --- Deletion ----------------------------------------------------------------------------------


def test_delete_removes_original_and_thumbnails_only(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    other, other_thumbnail = _image_document()
    name = document.file.name

    with django_capture_on_commit_callbacks(execute=True):
        document.delete()

    assert not _exists(name)
    assert not _exists(thumbnail)
    assert _exists(other.file.name)
    assert _exists(other_thumbnail)


def test_queryset_delete_removes_files(django_capture_on_commit_callbacks):
    documents = [_image_document() for _ in range(2)]
    kept, kept_thumbnail = _image_document()

    with django_capture_on_commit_callbacks(execute=True):
        Document.objects.exclude(pk=kept.pk).delete()

    for document, thumbnail in documents:
        assert not _exists(document.file.name)
        assert not _exists(thumbnail)
    assert _exists(kept.file.name)
    assert _exists(kept_thumbnail)


def test_admin_bulk_delete_removes_files(staff_author_client, django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    kept, kept_thumbnail = _image_document()

    with django_capture_on_commit_callbacks(execute=True):
        response = staff_author_client.post(
            reverse("admin:documents_document_changelist"),
            {
                "action": "delete_selected",
                admin.helpers.ACTION_CHECKBOX_NAME: [document.pk],
                "post": "yes",
            },
        )

    assert response.status_code == 302
    assert not Document.objects.filter(pk=document.pk).exists()
    assert not _exists(document.file.name)
    assert not _exists(thumbnail)
    assert _exists(kept.file.name)
    assert _exists(kept_thumbnail)


def test_admin_delete_view_removes_files(staff_author_client, django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()

    with django_capture_on_commit_callbacks(execute=True):
        response = staff_author_client.post(
            reverse("admin:documents_document_delete", args=[document.pk]), {"post": "yes"}
        )

    assert response.status_code == 302
    assert not _exists(document.file.name)
    assert not _exists(thumbnail)


# --- Replacement -------------------------------------------------------------------------------


def test_replacing_the_file_in_code_removes_the_old_one(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    old_name = document.file.name

    with django_capture_on_commit_callbacks(execute=True):
        document.file = ContentFile(_png_bytes("blue"), name="nouvelle.png")
        document.save()

    assert document.file.name != old_name
    assert not _exists(old_name)
    assert not _exists(thumbnail)
    document.refresh_from_db()
    with document.file.open("rb") as stored:
        assert stored.read() == _png_bytes("blue")


def test_replacing_the_file_from_the_admin_removes_the_old_one(
    staff_author_client, django_capture_on_commit_callbacks
):
    document, thumbnail = _image_document()
    old_name = document.file.name

    with django_capture_on_commit_callbacks(execute=True):
        response = staff_author_client.post(
            reverse("admin:documents_document_change", args=[document.pk]),
            {
                "title": document.title,
                "slug": document.slug,
                "file": SimpleUploadedFile("remplacement.txt", b"Nouveau contenu.\n"),
                "notes": "",
            },
        )

    assert response.status_code == 302, response.context["adminform"].form.errors
    document.refresh_from_db()
    assert document.file.name != old_name
    assert not _exists(old_name)
    assert not _exists(thumbnail)
    with document.file.open("rb") as stored:
        assert stored.read() == b"Nouveau contenu.\n"


@pytest.mark.parametrize("update_fields", [None, ["title"], ["title", "file"]])
def test_saving_without_changing_the_file_deletes_nothing(
    django_capture_on_commit_callbacks, update_fields
):
    document, thumbnail = _image_document()

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        document.title = "Titre modifié"
        document.save(update_fields=update_fields)

    assert callbacks == []
    assert _exists(document.file.name)
    assert _exists(thumbnail)


def test_admin_change_without_new_file_deletes_nothing(
    staff_author_client, django_capture_on_commit_callbacks
):
    document, thumbnail = _image_document()

    with django_capture_on_commit_callbacks(execute=True):
        response = staff_author_client.post(
            reverse("admin:documents_document_change", args=[document.pk]),
            {"title": "Nouveau titre", "slug": document.slug, "notes": ""},
        )

    assert response.status_code == 302
    assert _exists(document.file.name)
    assert _exists(thumbnail)


def test_changed_file_not_saved_by_update_fields_is_kept(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    old_name = document.file.name

    with django_capture_on_commit_callbacks(execute=True):
        document.file = "documents/2026/12/autre.png"
        document.save(update_fields=["title"])

    assert Document.objects.get(pk=document.pk).file.name == old_name
    assert _exists(old_name)
    assert _exists(thumbnail)


# --- Creation ----------------------------------------------------------------------------------


def test_create_document_keeps_its_file(author_user, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        document = create_document(
            title="Carte fictive",
            file=SimpleUploadedFile("carte.txt", b"Contenu fictif.\n"),
            tags=[],
            notes="",
            uploaded_by=author_user,
        )

    assert _exists(document.file.name)


def test_vault_upload_keeps_its_file(author_client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        response = author_client.post(
            reverse("documents:upload"),
            {
                "title": "Carte fictive",
                "file": SimpleUploadedFile("carte.txt", b"Contenu fictif.\n"),
                "notes": "",
            },
        )

    assert response.status_code == 302
    assert _exists(Document.objects.get().file.name)


def test_factory_creation_schedules_nothing(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks() as callbacks:
        DocumentFactory()

    assert callbacks == []


# --- Rollback ----------------------------------------------------------------------------------


class _Rollback(Exception):
    pass


def _delete_then_roll_back(document: Document) -> None:
    with transaction.atomic():
        document.delete()
        raise _Rollback


def _replace_then_roll_back(document: Document) -> None:
    with transaction.atomic():
        document.file = ContentFile(_png_bytes("blue"), name="nouvelle.png")
        document.save()
        raise _Rollback


def test_rolled_back_deletion_keeps_files(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    pk = document.pk

    with django_capture_on_commit_callbacks(execute=True), pytest.raises(_Rollback):
        _delete_then_roll_back(document)

    assert Document.objects.filter(pk=pk).exists()
    assert _exists(document.file.name)
    assert _exists(thumbnail)


def test_rolled_back_replacement_keeps_the_old_file(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    old_name = document.file.name

    with django_capture_on_commit_callbacks(execute=True), pytest.raises(_Rollback):
        _replace_then_roll_back(document)

    assert Document.objects.get(pk=document.pk).file.name == old_name
    assert _exists(old_name)
    assert _exists(thumbnail)


@pytest.mark.django_db(transaction=True)
def test_failing_cleanup_does_not_block_the_others(monkeypatch, caplog):
    first = DocumentFactory()
    second = DocumentFactory()
    real_cleanup = cleanup.delete_unreferenced_file

    def flaky(name, *args):
        if name == first.file.name:
            raise RuntimeError("unexpected")
        real_cleanup(name, *args)

    monkeypatch.setattr(cleanup, "delete_unreferenced_file", flaky)

    with caplog.at_level(logging.ERROR), transaction.atomic():
        first.delete()
        second.delete()

    assert _exists(first.file.name)
    assert not _exists(second.file.name)
    assert any("unexpected" in str(record.exc_info) for record in caplog.records)


@pytest.mark.django_db(transaction=True)
def test_real_commit_deletes_the_file():
    document = DocumentFactory()
    name = document.file.name

    document.delete()  # Autocommit: on_commit runs immediately.

    assert not _exists(name)


# --- Safety and errors -------------------------------------------------------------------------


def test_file_shared_with_another_document_is_kept(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    twin = DocumentFactory(file=document.file.name)
    assert twin.file.name == document.file.name

    with django_capture_on_commit_callbacks(execute=True):
        document.delete()

    assert _exists(twin.file.name)
    assert _exists(thumbnail)


def test_referenced_name_is_never_deleted(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()

    cleanup.delete_unreferenced_file(document.file.name)

    assert _exists(document.file.name)
    assert _exists(thumbnail)


def test_already_missing_file_is_not_an_error(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    default_storage.delete(document.file.name)

    with django_capture_on_commit_callbacks(execute=True):
        document.delete()

    assert not _exists(thumbnail)


def test_empty_name_deletes_nothing(django_capture_on_commit_callbacks):
    document = DocumentFactory()
    Document.objects.filter(pk=document.pk).update(file="")
    document.refresh_from_db()

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        document.delete()

    assert callbacks == []
    cleanup.delete_unreferenced_file("")  # No exception.


@pytest.mark.parametrize("failing", ["original", "thumbnail"])
def test_os_error_is_logged_and_the_rest_still_deleted(
    django_capture_on_commit_callbacks, monkeypatch, caplog, failing
):
    document, thumbnail = _image_document()
    name = document.file.name
    stuck, deleted = (name, thumbnail) if failing == "original" else (thumbnail, name)
    real_delete = FileSystemStorage.delete

    def failing_delete(storage, file_name):
        if file_name == stuck:
            raise PermissionError("read-only")
        real_delete(storage, file_name)

    monkeypatch.setattr(FileSystemStorage, "delete", failing_delete)

    with (
        caplog.at_level(logging.WARNING, logger=cleanup.__name__),
        django_capture_on_commit_callbacks(execute=True),
    ):
        document.delete()

    assert _exists(stuck)
    assert not _exists(deleted)
    # Exactly our own warning: Django would log an uncaught error itself, as an ERROR.
    (record,) = caplog.records
    assert (record.name, record.levelno) == (cleanup.__name__, logging.WARNING)
    assert name in record.getMessage()


# --- Stale and partial instances, fixtures -----------------------------------------------------


def _replace_file(document: Document) -> tuple[str, str]:
    """Replace the file of ``document``; returns the new file and thumbnail names."""
    document.file = ContentFile(_png_bytes("blue"), name="nouvelle.png")
    document.save()
    thumbnail = get_or_create_thumbnail(document)
    assert thumbnail
    return document.file.name, thumbnail


def test_saving_a_stale_instance_keeps_the_only_file_left(
    django_capture_on_commit_callbacks, caplog
):
    document, _ = _image_document()
    stale = Document.objects.get(pk=document.pk)
    with django_capture_on_commit_callbacks(execute=True):
        current, current_thumbnail = _replace_file(document)
    assert not _exists(stale.file.name)

    with (
        caplog.at_level(logging.WARNING, logger=cleanup.__name__),
        django_capture_on_commit_callbacks(execute=True),
    ):
        stale.title = "Titre périmé"
        stale.save()

    assert _exists(current)
    assert _exists(current_thumbnail)
    assert any(current in record.getMessage() for record in caplog.records)


def test_going_back_to_the_first_file_in_one_transaction(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    stale = Document.objects.get(pk=document.pk)

    with django_capture_on_commit_callbacks(execute=True):
        abandoned, abandoned_thumbnail = _replace_file(document)
        stale.save()

    assert _exists(stale.file.name)
    assert _exists(thumbnail)
    assert not _exists(abandoned)
    assert not _exists(abandoned_thumbnail)


def test_deleting_a_stale_instance_removes_the_current_file(django_capture_on_commit_callbacks):
    document, _ = _image_document()
    stale = Document.objects.get(pk=document.pk)
    with django_capture_on_commit_callbacks(execute=True):
        current, current_thumbnail = _replace_file(document)

    with django_capture_on_commit_callbacks(execute=True):
        stale.delete()

    assert not _exists(current)
    assert not _exists(current_thumbnail)


def test_deleting_with_a_deferred_file_removes_it(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()

    with django_capture_on_commit_callbacks(execute=True):
        Document.objects.defer("file").filter(pk=document.pk).delete()

    assert not Document.objects.filter(pk=document.pk).exists()
    assert not _exists(document.file.name)
    assert not _exists(thumbnail)


def test_loading_a_fixture_keeps_the_previous_file(django_capture_on_commit_callbacks):
    document, thumbnail = _image_document()
    old_name = document.file.name
    # The replacement exists: only ``raw=True`` protects the previous file here.
    document.file.name = default_storage.save("documents/fixture.txt", ContentFile(b"Fictif.\n"))
    fixture = serializers.serialize("json", [document])

    with django_capture_on_commit_callbacks(execute=True):
        for deserialized in serializers.deserialize("json", fixture):
            deserialized.save()

    assert Document.objects.get(pk=document.pk).file.name == "documents/fixture.txt"
    assert _exists(old_name)
    assert _exists(thumbnail)
