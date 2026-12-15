"""Vault upload service (ticket 025, D-015)."""

from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.tests.factories import UserFactory
from documents.models import Document
from documents.services import vault_write
from documents.services.vault_write import (
    MAX_UPLOAD_SIZE_BYTES,
    create_document,
    format_upload_limit,
    validate_upload_size,
)
from documents.tests.factories import DocumentTagFactory

pytestmark = pytest.mark.django_db

PRIVATE_NAME = "Jeanne-Fictive-passeport"


def _upload(name=f"{PRIVATE_NAME}.txt", data=b"Contenu fictif.\n"):
    return SimpleUploadedFile(name, data, content_type="text/plain")


def _stored_files() -> list[Path]:
    root = Path(settings.MEDIA_ROOT)
    if not root.exists():
        return []
    return [path for path in root.rglob("*") if path.is_file()]


def _create(**overrides):
    values = {
        "title": "Carte fictive",
        "file": _upload(),
        "tags": [],
        "notes": "",
        "uploaded_by": UserFactory(),
    }
    values.update(overrides)
    return create_document(**values)


def test_limit_is_fifty_mebibytes():
    assert MAX_UPLOAD_SIZE_BYTES == 50 * 1024 * 1024
    assert format_upload_limit() == "50 Mo"


def test_limit_is_read_at_call_time(monkeypatch):
    monkeypatch.setattr(vault_write, "MAX_UPLOAD_SIZE_BYTES", 10)

    assert format_upload_limit() == "10 octets"
    with pytest.raises(ValidationError):
        validate_upload_size(_upload(data=b"x" * 11))


def test_create_document_stores_file_tags_and_metadata():
    tags = [DocumentTagFactory(name="Concept"), DocumentTagFactory(name="Carte")]
    user = UserFactory()

    document = _create(
        title="  Carte fictive  ", tags=tags, notes="Note fictive.", uploaded_by=user
    )

    document.refresh_from_db()
    assert document.title == "Carte fictive"
    assert document.slug == "carte-fictive"
    assert set(document.tags.all()) == set(tags)
    assert document.notes == "Note fictive."
    assert document.uploaded_by == user
    assert document.file_size_bytes == len(b"Contenu fictif.\n")
    assert document.mime_type == "text/plain"
    assert document.file.read() == b"Contenu fictif.\n"
    assert len(_stored_files()) == 1


def test_original_name_is_dropped():
    document = _create()

    assert PRIVATE_NAME.lower() not in document.file.name.lower()
    assert PRIVATE_NAME.lower() not in document.slug
    assert document.file.name.endswith(".txt")
    assert all(PRIVATE_NAME not in path.name for path in _stored_files())


def test_same_title_gives_distinct_slugs():
    first = _create(title="Carte fictive")
    second = _create(title="Carte fictive", file=_upload())

    assert first.slug == "carte-fictive"
    assert second.slug == "carte-fictive-2"


@pytest.mark.parametrize(
    ("title", "filename", "field"),
    [
        pytest.param("Outil", "outil.exe", "file", id="exe"),
        pytest.param("Page", "page.html", "file", id="html"),
        pytest.param("   ", "fictif.txt", "title", id="blank-title"),
    ],
)
def test_invalid_input_is_rejected_without_writing(title, filename, field):
    with pytest.raises(ValidationError) as error:
        _create(title=title, file=_upload(name=filename))

    assert field in error.value.message_dict
    assert not Document.objects.exists()
    assert _stored_files() == []


def test_empty_file_is_rejected():
    with pytest.raises(ValidationError) as error:
        _create(file=_upload(data=b""))

    assert error.value.messages == ["Le fichier envoyé est vide."]
    assert not Document.objects.exists()
    assert _stored_files() == []


def test_size_limit_is_enforced_without_the_form(monkeypatch):
    monkeypatch.setattr(vault_write, "MAX_UPLOAD_SIZE_BYTES", 8)

    with pytest.raises(ValidationError) as error:
        _create(file=_upload(data=b"x" * 9))

    assert "8 octets" in error.value.messages[0]
    assert PRIVATE_NAME not in error.value.messages[0]
    assert not Document.objects.exists()
    assert _stored_files() == []

    document = _create(file=_upload(data=b"x" * 8))
    assert document.file_size_bytes == 8


def test_failure_before_file_write_deletes_nothing(monkeypatch):
    """Until the file is written, its name is still the client's one: never delete that path."""
    deleted = []

    def failing_storage_save(self, *args, **kwargs):
        raise OSError("disk failure")

    monkeypatch.setattr(FileSystemStorage, "save", failing_storage_save)
    monkeypatch.setattr(FileSystemStorage, "delete", lambda self, name: deleted.append(name))

    with pytest.raises(OSError, match="disk failure"):
        _create()

    assert deleted == []
    assert not Document.objects.exists()


def test_failure_after_file_write_leaves_no_file_and_no_document(monkeypatch):
    def failing_set(self, *args, **kwargs):
        raise RuntimeError("tag failure")

    monkeypatch.setattr(Document.tags.related_manager_cls, "set", failing_set)

    with pytest.raises(RuntimeError, match="tag failure"):
        _create(tags=[DocumentTagFactory()])

    assert not Document.objects.exists()
    assert _stored_files() == []


def test_failure_while_saving_row_deletes_the_file(monkeypatch):
    def failing_save(self, *args, **kwargs):
        assert self.file._committed, "the file must already be written"
        raise RuntimeError("save failure")

    monkeypatch.setattr(Document, "save", failing_save)

    with pytest.raises(RuntimeError, match="save failure"):
        _create()

    assert not Document.objects.exists()
    assert _stored_files() == []
