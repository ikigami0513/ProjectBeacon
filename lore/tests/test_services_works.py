import pytest
from django.core.exceptions import FieldFetchBlocked
from django.db import connection
from django.test.utils import CaptureQueriesContext

from documents.tests.factories import DocumentFactory
from lore.models import CanonStatus, Entity
from lore.services.works import entities_in_work, work_appearances
from lore.tests.factories import EntityFactory, WorkAppearanceFactory, WorkFactory

pytestmark = pytest.mark.django_db

HIDDEN_STATUSES = [CanonStatus.DRAFT, CanonStatus.HYPOTHESIS, CanonStatus.RETCON]


def canon(**kwargs) -> Entity:
    return EntityFactory(canon_status=CanonStatus.CANON, **kwargs)


# --------------------------------------------------------------------------------------------
# entities_in_work
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("reader_view", [False, True])
def test_entities_in_work_keeps_only_entities_of_the_work(reader_view):
    work = WorkFactory()
    inside = canon(name="Alpha")
    WorkAppearanceFactory(work=work, entity=inside)
    WorkAppearanceFactory(entity=canon(name="Ailleurs"))
    canon(name="Nulle part")

    result = entities_in_work(Entity.objects.all(), work, reader_view=reader_view)

    assert list(result) == [inside]


def test_entity_in_several_works_appears_once():
    work, other = WorkFactory(), WorkFactory()
    entity = canon()
    WorkAppearanceFactory(work=work, entity=entity)
    WorkAppearanceFactory(work=other, entity=entity)

    assert list(entities_in_work(Entity.objects.all(), work, reader_view=False)) == [entity]
    # Even when the queryset already joins the appearances.
    joined = Entity.objects.filter(work_appearances__work__in=[work, other])
    assert list(entities_in_work(joined.distinct(), work, reader_view=True)) == [entity]


def test_entities_in_work_without_appearance_is_empty():
    canon()

    assert not entities_in_work(Entity.objects.all(), WorkFactory(), reader_view=False).exists()


@pytest.mark.parametrize("reader_view", [False, True])
def test_no_work_means_the_whole_universe(reader_view):
    in_work, outside = canon(), canon()
    WorkAppearanceFactory(entity=in_work)

    result = entities_in_work(Entity.objects.all(), None, reader_view=reader_view)

    assert set(result) == {in_work, outside}


def test_no_work_in_author_view_returns_the_queryset_unchanged():
    queryset = Entity.objects.filter(name__startswith="A")

    assert entities_in_work(queryset, None, reader_view=False) is queryset


def test_entities_in_work_keeps_the_given_filters():
    work = WorkFactory()
    kept, filtered_out = canon(name="Alpha"), canon(name="Bêta")
    for entity in (kept, filtered_out):
        WorkAppearanceFactory(work=work, entity=entity)

    result = entities_in_work(Entity.objects.filter(name__startswith="A"), work, reader_view=False)

    assert list(result) == [kept]


@pytest.mark.parametrize("work_given", [True, False])
def test_reader_never_sees_hidden_entities_of_a_work(work_given):
    work = WorkFactory()
    visible = canon()
    WorkAppearanceFactory(work=work, entity=visible)
    hidden = [EntityFactory(canon_status=status) for status in HIDDEN_STATUSES]
    for entity in hidden:
        WorkAppearanceFactory(work=work, entity=entity)

    reader = entities_in_work(Entity.objects.all(), work if work_given else None, reader_view=True)
    author = entities_in_work(Entity.objects.all(), work if work_given else None, reader_view=False)

    assert list(reader) == [visible]
    assert set(author) == {visible, *hidden}


def test_reader_cannot_read_author_notes_of_entities_in_work():
    work = WorkFactory()
    WorkAppearanceFactory(work=work, entity=canon(author_notes="Secret fictif"))

    (entity,) = entities_in_work(Entity.objects.all(), work, reader_view=True)

    assert entity.name
    with pytest.raises(FieldFetchBlocked):
        entity.author_notes  # noqa: B018


def test_author_reads_author_notes_of_entities_in_work():
    work = WorkFactory()
    WorkAppearanceFactory(work=work, entity=EntityFactory(author_notes="Secret fictif"))

    (entity,) = entities_in_work(Entity.objects.all(), work, reader_view=False)

    assert entity.author_notes == "Secret fictif"


# --------------------------------------------------------------------------------------------
# work_appearances
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("reader_view", [False, True])
def test_work_appearances_ordered_by_work_title_then_pk(reader_view):
    entity = canon()
    gamma = WorkAppearanceFactory(entity=entity, work__title="Gamma", role_label="Antagoniste")
    alpha = WorkAppearanceFactory(entity=entity, work__title="Alpha")
    WorkAppearanceFactory(work=alpha.work)  # Another entity in the same work.

    result = work_appearances(entity, reader_view=reader_view)

    assert result == [alpha, gamma]
    assert [appearance.role_label for appearance in result] == ["", "Antagoniste"]


@pytest.mark.parametrize("reader_view", [False, True])
def test_work_appearances_use_a_constant_number_of_queries(reader_view):
    def captured(count):
        entity = canon()
        for _ in range(count):
            WorkAppearanceFactory(entity=entity, work__cover_document=DocumentFactory())
        with CaptureQueriesContext(connection) as queries:
            for appearance in work_appearances(entity, reader_view=reader_view):
                appearance.role_label, appearance.work_notes_markdown  # noqa: B018
                appearance.work.title, appearance.work.cover_document.title  # noqa: B018
        return len(queries)

    assert captured(1) == captured(5) == 1


@pytest.mark.parametrize("status", HIDDEN_STATUSES)
def test_hidden_entity_has_no_appearances_for_readers(status):
    entity = EntityFactory(canon_status=status)
    appearance = WorkAppearanceFactory(entity=entity)

    with CaptureQueriesContext(connection) as queries:
        assert work_appearances(entity, reader_view=True) == []
    assert len(queries) == 0
    assert work_appearances(entity, reader_view=False) == [appearance]


def test_entity_without_appearance_has_none():
    assert work_appearances(canon(), reader_view=True) == []


def test_reader_cannot_read_cover_document_notes_of_a_work():
    entity = canon()
    cover = DocumentFactory(title="Couverture fictive", notes="Note privée fictive")
    WorkAppearanceFactory(entity=entity, work__title="Œuvre fictive", work__cover_document=cover)

    (appearance,) = work_appearances(entity, reader_view=True)

    assert appearance.work.title == "Œuvre fictive"
    assert appearance.work.summary == ""
    assert appearance.work.cover_document.title == "Couverture fictive"
    assert appearance.work.cover_document.file
    with pytest.raises(FieldFetchBlocked):
        appearance.work.cover_document.notes  # noqa: B018


def test_author_reads_cover_document_notes_of_a_work():
    entity = EntityFactory()
    cover = DocumentFactory(notes="Note privée fictive")
    WorkAppearanceFactory(entity=entity, work__cover_document=cover)

    (appearance,) = work_appearances(entity, reader_view=False)

    assert appearance.work.cover_document.notes == "Note privée fictive"


@pytest.mark.parametrize("reader_view", [False, True])
def test_work_without_cover_document(reader_view):
    entity = canon()
    WorkAppearanceFactory(entity=entity, work__title="Sans couverture")

    with CaptureQueriesContext(connection) as queries:
        (appearance,) = work_appearances(entity, reader_view=reader_view)
        assert appearance.work.title == "Sans couverture"
        assert appearance.work.cover_document is None
    assert len(queries) == 1


def test_reader_cannot_reach_the_entity_through_an_appearance():
    entity = canon(author_notes="Secret fictif")
    WorkAppearanceFactory(entity=entity)

    (appearance,) = work_appearances(entity, reader_view=True)

    assert appearance.entity_id == entity.pk
    with pytest.raises(FieldFetchBlocked):
        appearance.entity  # noqa: B018


@pytest.mark.parametrize("reader_view", [False, True])
def test_work_notes_are_visible_in_both_modes(reader_view):
    """D-016: appearance notes are not private, unlike the entity's author notes."""
    entity = canon()
    WorkAppearanceFactory(entity=entity, work_notes_markdown="**État** fictif dans l'œuvre")

    (appearance,) = work_appearances(entity, reader_view=reader_view)

    assert appearance.work_notes_markdown == "**État** fictif dans l'œuvre"
