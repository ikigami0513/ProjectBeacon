"""Selection of vault documents for the ZIP download (ticket 026)."""

import io
import zipfile

import pytest
from django.core.exceptions import ValidationError

from documents.models import Document
from documents.services import selection
from documents.tests.factories import DocumentFactory

pytestmark = pytest.mark.django_db


def _names(buffer: io.BytesIO) -> list[str]:
    return sorted(zipfile.ZipFile(buffer).namelist())


def _set_size(document: Document, size: int) -> None:
    Document.objects.filter(pk=document.pk).update(file_size_bytes=size)


def test_limit_is_200_mebibytes():
    assert selection.MAX_SELECTION_SIZE_BYTES == 200 * 1024 * 1024
    assert selection.format_selection_limit() == "200 Mo"


def test_select_documents_ignores_blank_repeated_and_unknown_slugs():
    first = DocumentFactory(slug="premier")
    second = DocumentFactory(slug="second")
    DocumentFactory(slug="autre")

    selected = selection.select_documents(
        ["premier", "", "  ", "second", "premier", " second ", "inconnu"]
    )

    assert sorted(selected, key=lambda document: document.slug) == [first, second]


def test_archive_holds_exactly_the_selection_once_each():
    DocumentFactory(slug="premier", file__data=b"un")
    DocumentFactory(slug="second", file__filename="carte.md", file__data=b"deux")
    DocumentFactory(slug="ignore")

    buffer = selection.build_selection_zip(["premier", "second", "premier", "inconnu"])

    archive = zipfile.ZipFile(buffer)
    assert sorted(archive.namelist()) == ["premier.txt", "second.md"]
    assert archive.read("premier.txt") == b"un"
    assert archive.read("second.md") == b"deux"


@pytest.mark.parametrize("slugs", [[], [""], ["inconnu", "autre-inconnu"]])
def test_empty_selection_raises(slugs):
    DocumentFactory(slug="premier")

    with pytest.raises(ValidationError) as error:
        selection.build_selection_zip(slugs)

    assert error.value.code == "empty"


def test_selection_at_the_limit_is_accepted(monkeypatch):
    first = DocumentFactory(slug="premier")
    second = DocumentFactory(slug="second")
    _set_size(first, selection.MAX_SELECTION_SIZE_BYTES - 10)
    _set_size(second, 10)

    assert _names(selection.build_selection_zip(["premier", "second"])) == [
        "premier.txt",
        "second.txt",
    ]


def test_oversized_selection_is_refused_before_building(monkeypatch):
    first = DocumentFactory(slug="premier")
    second = DocumentFactory(slug="second")
    _set_size(first, selection.MAX_SELECTION_SIZE_BYTES - 10)
    _set_size(second, 11)
    calls = []
    monkeypatch.setattr(selection, "build_documents_zip", lambda documents: calls.append(1))

    with pytest.raises(ValidationError) as error:
        selection.build_selection_zip(["premier", "second"])

    assert error.value.code == "too_large"
    assert "200 Mo" in error.value.messages[0]
    assert calls == []


def test_size_ignores_unselected_documents():
    DocumentFactory(slug="premier")
    _set_size(DocumentFactory(slug="enorme"), selection.MAX_SELECTION_SIZE_BYTES + 1)

    assert _names(selection.build_selection_zip(["premier"])) == ["premier.txt"]


def test_missing_stored_file_is_skipped():
    DocumentFactory(slug="premier")
    vanished = DocumentFactory(slug="disparu")
    vanished.file.storage.delete(vanished.file.name)

    assert _names(selection.build_selection_zip(["premier", "disparu"])) == ["premier.txt"]
