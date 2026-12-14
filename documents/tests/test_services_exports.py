import logging
import zipfile

import pytest

from documents.models import Document
from documents.services.exports import build_documents_zip
from documents.tests.factories import DocumentFactory

pytestmark = pytest.mark.django_db


def _open(buffer) -> zipfile.ZipFile:
    return zipfile.ZipFile(buffer)


def test_archive_has_one_entry_per_document_named_after_slug():
    first = DocumentFactory(slug="carte-fictive", file__filename="x.PNG", file__data=b"png-data")
    second = DocumentFactory(slug="notes-fictives", file__filename="y.txt", file__data=b"texte")

    archive = _open(build_documents_zip([first, second]))

    assert archive.testzip() is None
    assert archive.namelist() == ["carte-fictive.png", "notes-fictives.txt"]
    assert archive.read("carte-fictive.png") == b"png-data"
    assert archive.read("notes-fictives.txt") == b"texte"


def test_entries_never_contain_the_storage_path():
    document = DocumentFactory(slug="plan-fictif")

    archive = _open(build_documents_zip([document]))

    assert document.file.name.startswith("documents/")
    assert all("/" not in name for name in archive.namelist())


def test_entries_are_deflated_and_follow_queryset_order():
    DocumentFactory(slug="b-doc")
    DocumentFactory(slug="a-doc")
    DocumentFactory(slug="c-doc")

    archive = _open(build_documents_zip(Document.objects.order_by("slug")))

    assert archive.namelist() == ["a-doc.txt", "b-doc.txt", "c-doc.txt"]
    assert {info.compress_type for info in archive.infolist()} == {zipfile.ZIP_DEFLATED}


def test_buffer_is_rewound():
    assert build_documents_zip([DocumentFactory()]).tell() == 0


def test_case_only_collision_gets_numbered_suffix():
    upper = DocumentFactory(slug="Plan", file__filename="a.pdf", file__data=b"upper")
    lower = DocumentFactory(slug="plan", file__filename="b.pdf", file__data=b"lower")

    archive = _open(build_documents_zip([upper, lower]))

    assert archive.namelist() == ["Plan.pdf", "plan-2.pdf"]
    assert archive.read("Plan.pdf") == b"upper"
    assert archive.read("plan-2.pdf") == b"lower"


def test_suffix_skips_names_already_taken():
    documents = [
        DocumentFactory(slug="plan-2", file__filename="a.pdf"),
        DocumentFactory(slug="Plan", file__filename="b.pdf"),
        DocumentFactory(slug="plan", file__filename="c.pdf"),
    ]

    archive = _open(build_documents_zip(documents))

    assert archive.namelist() == ["plan-2.pdf", "Plan.pdf", "plan-3.pdf"]


def test_same_slug_with_different_extension_does_not_collide():
    documents = [
        DocumentFactory(slug="Plan", file__filename="a.pdf"),
        DocumentFactory(slug="plan", file__filename="b.png"),
    ]

    assert _open(build_documents_zip(documents)).namelist() == ["Plan.pdf", "plan.png"]


def test_missing_file_is_skipped_with_warning(caplog):
    kept = DocumentFactory(slug="present", file__data=b"ok")
    missing = DocumentFactory(slug="disparu")
    missing.file.storage.delete(missing.file.name)

    with caplog.at_level(logging.WARNING, logger="documents.services.exports"):
        archive = _open(build_documents_zip([missing, kept]))

    assert archive.namelist() == ["present.txt"]
    assert archive.read("present.txt") == b"ok"
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert warnings[0].name == "documents.services.exports"
    assert "disparu" in warnings[0].getMessage()


def test_missing_file_does_not_reserve_its_name():
    missing = DocumentFactory(slug="Plan", file__filename="a.pdf")
    missing.file.storage.delete(missing.file.name)
    kept = DocumentFactory(slug="plan", file__filename="b.pdf")

    assert _open(build_documents_zip([missing, kept])).namelist() == ["plan.pdf"]


def test_all_files_missing_gives_valid_empty_archive():
    documents = [DocumentFactory(), DocumentFactory()]
    for document in documents:
        document.file.storage.delete(document.file.name)

    archive = _open(build_documents_zip(documents))

    assert archive.testzip() is None
    assert archive.namelist() == []


def test_empty_queryset_gives_valid_empty_archive():
    archive = _open(build_documents_zip(Document.objects.none()))

    assert archive.testzip() is None
    assert archive.namelist() == []


def test_unexpected_errors_are_not_swallowed(monkeypatch):
    document = DocumentFactory()

    def explode(*args, **kwargs):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(document.file.storage, "open", explode)

    with pytest.raises(RuntimeError):
        build_documents_zip([document])
