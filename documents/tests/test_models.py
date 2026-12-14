import datetime
import re

import pytest
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db.models import ProtectedError
from django.utils import timezone

from accounts.tests.factories import UserFactory
from documents.models import Document, DocumentTag, document_upload_path
from documents.tests.factories import DocumentFactory, DocumentTagFactory

pytestmark = pytest.mark.django_db

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


# --------------------------------------------------------------------------------------------
# DocumentTag
# --------------------------------------------------------------------------------------------


def test_tag_str_is_name():
    assert str(DocumentTagFactory.build(name="Carte source")) == "Carte source"


def test_tag_slug_generated_from_name():
    tag = DocumentTag.objects.create(name="Concept art")

    assert tag.slug == "concept-art"


def test_tag_provided_slug_is_kept():
    tag = DocumentTag.objects.create(name="Croquis", slug="mes-croquis")

    assert tag.slug == "mes-croquis"


def test_tag_slug_collision_gets_suffix():
    DocumentTag.objects.create(name="Référence")
    other = DocumentTag.objects.create(name="Reference")

    assert other.slug == "reference-2"


def test_tag_field_definitions():
    name = DocumentTag._meta.get_field("name")
    slug = DocumentTag._meta.get_field("slug")

    assert (name.max_length, name.unique) == (80, True)
    assert (slug.max_length, slug.unique) == (90, True)


# --------------------------------------------------------------------------------------------
# Document: fields and str
# --------------------------------------------------------------------------------------------


def test_document_str_is_title():
    assert str(DocumentFactory.build(title="Plan de la cité")) == "Plan de la cité"


def test_document_field_definitions():
    meta = Document._meta

    assert meta.get_field("title").max_length == 200
    assert (meta.get_field("slug").max_length, meta.get_field("slug").unique) == (210, True)
    assert meta.get_field("file").upload_to is document_upload_path
    tags = meta.get_field("tags")
    assert tags.blank is True
    assert tags.related_model is DocumentTag
    assert tags.remote_field.related_name == "documents"
    assert meta.get_field("notes").blank is True
    assert meta.get_field("file_size_bytes").default == 0
    assert (meta.get_field("mime_type").max_length, meta.get_field("mime_type").blank) == (
        100,
        True,
    )
    assert meta.get_field("uploaded_by").remote_field.related_name == "uploaded_documents"
    assert meta.get_field("uploaded_at").auto_now_add is True


def test_no_document_type_field():
    assert "document_type" not in {f.name for f in Document._meta.get_fields()}


def test_verbose_names_are_french():
    assert Document._meta.verbose_name == "document"
    assert DocumentTag._meta.verbose_name == "étiquette de document"
    assert DocumentTag._meta.verbose_name_plural == "étiquettes de document"


def test_tags_relation():
    tag = DocumentTagFactory()
    document = DocumentFactory(tags=[tag])

    assert list(tag.documents.all()) == [document]


# --------------------------------------------------------------------------------------------
# Extension validation (full_clean only)
# --------------------------------------------------------------------------------------------


def _unsaved_document(filename: str) -> Document:
    return Document(
        title="Fichier fictif",
        slug="fichier-fictif",
        file=ContentFile(b"data", name=filename),
        uploaded_by=UserFactory(),
    )


@pytest.mark.parametrize(
    "filename",
    ["a.pdf", "a.jpg", "a.jpeg", "a.png", "a.webp", "a.svg", "a.md", "a.txt", "a.PNG", "a.Pdf"],
)
def test_full_clean_accepts_allowed_extensions(filename):
    _unsaved_document(filename).full_clean()


@pytest.mark.parametrize("filename", ["a.exe", "a.EXE", "a.html", "noextension"])
def test_full_clean_rejects_other_extensions(filename):
    with pytest.raises(ValidationError) as excinfo:
        _unsaved_document(filename).full_clean()

    assert "file" in excinfo.value.message_dict


# --------------------------------------------------------------------------------------------
# Slug
# --------------------------------------------------------------------------------------------


def test_slug_generated_from_title():
    assert DocumentFactory(title="Carte de l'Archipel").slug == "carte-de-larchipel"


def test_slug_collisions_get_incrementing_suffix():
    slugs = [DocumentFactory(title="Titre").slug for _ in range(3)]

    assert slugs == ["titre", "titre-2", "titre-3"]


def test_provided_slug_is_kept():
    assert DocumentFactory(title="Titre", slug="mon-slug").slug == "mon-slug"


def test_resave_keeps_slug():
    document = DocumentFactory(title="Titre")
    document.title = "Autre titre"
    document.save()

    document.refresh_from_db()
    assert document.slug == "titre"


def test_slug_falls_back_when_title_has_no_slug_characters():
    assert DocumentFactory(title="???").slug == "document"


def test_long_title_slug_with_suffix_fits_max_length():
    title = "a" * 200
    DocumentFactory(title=title)

    second = DocumentFactory(title=title)

    assert second.slug.endswith("-2")
    assert len(second.slug) <= 210


def test_slug_longer_than_max_length_is_truncated():
    # Each "ﬃ" ligature slugifies to "ffi": a 100-character title gives a 300-character slug.
    title = "ﬃ" * 100

    first = DocumentFactory(title=title)
    second = DocumentFactory(title=title)

    assert first.slug == "ffi" * 70
    assert second.slug == "ffi" * 69 + "f-2"
    assert len(second.slug) == 210


# --------------------------------------------------------------------------------------------
# Upload path
# --------------------------------------------------------------------------------------------


def test_upload_path_format(monkeypatch):
    frozen = datetime.datetime(2031, 3, 15, 12, 0, tzinfo=datetime.UTC)
    monkeypatch.setattr(timezone, "now", lambda: frozen)

    path = document_upload_path(None, "Mon Plan Secret.PNG")

    assert re.fullmatch(r"documents/2031/03/[0-9a-f]{8}\.png", path)


def test_upload_path_is_random():
    assert document_upload_path(None, "a.txt") != document_upload_path(None, "a.txt")


def test_upload_path_uses_local_date(monkeypatch):
    # 23:30 UTC on 31 January is already 1 February in Europe/Paris (TIME_ZONE).
    frozen = datetime.datetime(2031, 1, 31, 23, 30, tzinfo=datetime.UTC)
    monkeypatch.setattr(timezone, "now", lambda: frozen)

    assert document_upload_path(None, "a.pdf").startswith("documents/2031/02/")


def test_saved_file_is_stored_under_upload_path():
    document = DocumentFactory(file__filename="Croquis.JPG", file__data=b"jpeg")

    assert re.fullmatch(r"documents/\d{4}/\d{2}/[0-9a-f]{8}\.jpg", document.file.name)
    assert document.file.storage.exists(document.file.name)


# --------------------------------------------------------------------------------------------
# Automatic size and MIME type
# --------------------------------------------------------------------------------------------


def test_file_size_is_computed_on_save():
    document = DocumentFactory(file__data=b"x" * 1234)

    document.refresh_from_db()
    assert document.file_size_bytes == 1234


@pytest.mark.parametrize(
    ("filename", "expected"),
    [("a.pdf", "application/pdf"), ("a.png", "image/png"), ("a.jpg", "image/jpeg")],
)
def test_mime_type_is_detected_on_save(filename, expected):
    document = DocumentFactory(file__filename=filename, file__data=PNG_BYTES)

    document.refresh_from_db()
    assert document.mime_type == expected


def test_mime_type_is_empty_when_unknown():
    document = DocumentFactory(file__filename="data.zzzunknown")

    assert document.mime_type == ""


def test_metadata_updated_when_file_replaced():
    document = DocumentFactory(file__filename="a.txt", file__data=b"abc")
    document.file = ContentFile(b"x" * 50, name="b.pdf")
    document.save()

    document.refresh_from_db()
    assert (document.file_size_bytes, document.mime_type) == (50, "application/pdf")


def test_save_does_not_validate_extension():
    document = DocumentFactory(file__filename="tool.exe")

    assert document.pk is not None


# --------------------------------------------------------------------------------------------
# is_image
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("filename", ["a.jpg", "a.jpeg", "a.png", "a.webp", "a.svg", "a.PNG"])
def test_is_image_true_for_image_extensions(filename):
    assert Document(file=filename).is_image is True


@pytest.mark.parametrize("filename", ["a.pdf", "a.md", "a.txt"])
def test_is_image_false_for_other_extensions(filename):
    assert Document(file=filename).is_image is False


def test_is_image_ignores_mime_type():
    assert Document(file="a.txt", mime_type="image/png").is_image is False


def test_is_image_false_without_file():
    assert Document().is_image is False


# --------------------------------------------------------------------------------------------
# uploaded_by protection
# --------------------------------------------------------------------------------------------


def test_deleting_uploader_is_protected():
    document = DocumentFactory()

    with pytest.raises(ProtectedError):
        document.uploaded_by.delete()


def test_user_reverse_relation():
    document = DocumentFactory()

    assert list(document.uploaded_by.uploaded_documents.all()) == [document]
