import pytest
from django.contrib.sessions.backends.db import SessionStore
from django.core.exceptions import FieldFetchBlocked
from django.test import RequestFactory

from accounts.services.visibility import READER_PREVIEW_SESSION_KEY
from accounts.tests.factories import UserFactory
from documents.tests.factories import DocumentFactory
from lore.models import CanonStatus, Entity
from lore.services.visibility import entity_queryset_for, visible_author_notes, visible_entities
from lore.tests.factories import EntityFactory

pytestmark = pytest.mark.django_db

NOTES = "Notes secrètes fictives."


def make_request(*, reader=False, preview=False):
    request = RequestFactory().get("/")
    request.user = UserFactory(reader=reader)
    request.session = SessionStore()
    if preview:
        request.session[READER_PREVIEW_SESSION_KEY] = True
    return request


READER_MODES = {
    "reader": {"reader": True},
    "reader_preview": {"preview": True},
}


@pytest.fixture
def one_entity_per_status():
    return {
        status: EntityFactory(name=f"Fiche {status}", canon_status=status, author_notes=NOTES)
        for status in CanonStatus.values
    }


# --------------------------------------------------------------------------------------------
# Status filter
# --------------------------------------------------------------------------------------------


def test_visible_entities_reader_view_only_returns_canon(one_entity_per_status):
    queryset = visible_entities(Entity.objects.all(), reader_view=True)

    assert list(queryset) == [one_entity_per_status[CanonStatus.CANON]]


def test_visible_entities_author_view_returns_every_status(one_entity_per_status):
    queryset = visible_entities(Entity.objects.all(), reader_view=False)

    assert set(queryset) == set(one_entity_per_status.values())


def test_visible_entities_keeps_the_given_filters(one_entity_per_status):
    EntityFactory(name="Autre canon", canon_status=CanonStatus.CANON)
    base = Entity.objects.filter(name__startswith="Fiche")

    assert list(visible_entities(base, reader_view=True)) == [
        one_entity_per_status[CanonStatus.CANON]
    ]


@pytest.mark.parametrize("mode", READER_MODES)
def test_entity_queryset_for_reader_modes_only_returns_canon(one_entity_per_status, mode):
    queryset = entity_queryset_for(make_request(**READER_MODES[mode]))

    assert {entity.canon_status for entity in queryset} == {CanonStatus.CANON}
    assert list(queryset) == [one_entity_per_status[CanonStatus.CANON]]


def test_entity_queryset_for_author_returns_every_status(one_entity_per_status):
    queryset = entity_queryset_for(make_request())

    assert {entity.canon_status for entity in queryset} == set(CanonStatus.values)


# --------------------------------------------------------------------------------------------
# Author notes
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", READER_MODES)
def test_reading_author_notes_in_reader_modes_raises(mode):
    EntityFactory(canon_status=CanonStatus.CANON, author_notes=NOTES)

    entity = entity_queryset_for(make_request(**READER_MODES[mode])).get()

    with pytest.raises(FieldFetchBlocked):
        _ = entity.author_notes


@pytest.mark.parametrize("mode", READER_MODES)
def test_foreign_keys_stay_readable_in_reader_modes(mode, django_assert_num_queries):
    cover = DocumentFactory(title="Couverture fictive")
    expected = EntityFactory(canon_status=CanonStatus.CANON, cover_document=cover)
    request = make_request(**READER_MODES[mode])

    entity = entity_queryset_for(request).get()

    with django_assert_num_queries(0):
        assert entity.category == expected.category
        assert entity.cover_document.title == "Couverture fictive"
        assert entity.created_by == expected.created_by
        assert entity.summary == expected.summary


@pytest.mark.parametrize("mode", READER_MODES)
def test_reading_cover_document_notes_in_reader_modes_raises(mode):
    cover = DocumentFactory(notes=NOTES)
    EntityFactory(canon_status=CanonStatus.CANON, cover_document=cover)

    entity = entity_queryset_for(make_request(**READER_MODES[mode])).get()

    with pytest.raises(FieldFetchBlocked):
        _ = entity.cover_document.notes


def test_author_reads_cover_document_notes_normally():
    EntityFactory(cover_document=DocumentFactory(notes=NOTES))

    assert entity_queryset_for(make_request()).get().cover_document.notes == NOTES


def test_missing_cover_document_is_readable_in_reader_view():
    EntityFactory(canon_status=CanonStatus.CANON, cover_document=None)

    entity = visible_entities(Entity.objects.all(), reader_view=True).get()

    assert entity.cover_document is None


def test_author_reads_notes_normally():
    EntityFactory(canon_status=CanonStatus.DRAFT, author_notes=NOTES)

    entity = entity_queryset_for(make_request()).get()

    assert entity.author_notes == NOTES
    assert visible_author_notes(entity, reader_view=False) == NOTES


@pytest.mark.parametrize("mode", READER_MODES)
def test_visible_author_notes_is_empty_in_reader_modes(mode):
    EntityFactory(canon_status=CanonStatus.CANON, author_notes=NOTES)
    entity = entity_queryset_for(make_request(**READER_MODES[mode])).get()

    # Would raise FieldFetchBlocked if the field were read.
    assert visible_author_notes(entity, reader_view=True) == ""


def test_visible_author_notes_does_not_read_a_loaded_field_in_reader_view():
    entity = EntityFactory(author_notes=NOTES)

    assert visible_author_notes(entity, reader_view=True) == ""
    assert entity.author_notes == NOTES


def test_saving_an_entity_from_reader_preview_keeps_its_notes():
    EntityFactory(name="Nom initial", canon_status=CanonStatus.CANON, author_notes=NOTES)
    entity = entity_queryset_for(make_request(preview=True)).get()

    entity.name = "Nom modifié"
    entity.save()

    stored = Entity.objects.get()
    assert (stored.name, stored.author_notes) == ("Nom modifié", NOTES)
