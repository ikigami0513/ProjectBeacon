import itertools

import pytest
from django.contrib.sessions.backends.db import SessionStore
from django.core.exceptions import FieldFetchBlocked
from django.test import RequestFactory

from accounts.services.visibility import READER_PREVIEW_SESSION_KEY
from accounts.tests.factories import UserFactory
from lore.models import CanonStatus
from lore.services.relations import (
    MAX_DEPTH,
    Direction,
    grouped_relations,
    hierarchy_breadcrumb,
)
from lore.services.visibility import entity_queryset_for
from lore.tests.factories import EntityFactory, EntityRelationFactory, RelationTypeFactory

pytestmark = pytest.mark.django_db

CANON = CanonStatus.CANON
NOTES = "Notes secrètes fictives."


def canon(name, **kwargs):
    return EntityFactory(name=name, canon_status=CANON, **kwargs)


def summary(groups):
    """``[(label, direction, [(entity name, note), …]), …]``, easy to compare."""
    return [
        (
            group.label,
            group.direction,
            [(entry.entity.name, entry.note) for entry in group.entries],
        )
        for group in groups
    ]


def make_request(*, reader=False, preview=False):
    request = RequestFactory().get("/")
    request.user = UserFactory(reader=reader)
    request.session = SessionStore()
    if preview:
        request.session[READER_PREVIEW_SESSION_KEY] = True
    return request


@pytest.fixture
def member_of():
    return RelationTypeFactory(name="Membre fictif de", inverse_name="Compte parmi ses membres")


@pytest.fixture
def ally_of():
    return RelationTypeFactory(name="Allié fictif de", inverse_name="Allié fictif de")


@pytest.fixture
def located_in():
    return RelationTypeFactory(
        name="Situé fictif dans", inverse_name="Contient", is_hierarchical=True
    )


# --------------------------------------------------------------------------------------------
# grouped_relations: labels and directions
# --------------------------------------------------------------------------------------------


def test_direct_label_on_source_and_inverse_label_on_target(member_of):
    hero, guild = canon("Héros"), canon("Guilde")
    EntityRelationFactory(source=hero, target=guild, relation_type=member_of, note="Depuis peu")

    assert summary(grouped_relations(hero, reader_view=False)) == [
        ("Membre fictif de", Direction.OUTGOING, [("Guilde", "Depuis peu")])
    ]
    assert summary(grouped_relations(guild, reader_view=False)) == [
        ("Compte parmi ses membres", Direction.INCOMING, [("Héros", "Depuis peu")])
    ]


def test_group_exposes_its_relation_type(member_of):
    hero = canon("Héros")
    EntityRelationFactory(source=hero, relation_type=member_of)

    (group,) = grouped_relations(hero, reader_view=False)

    assert group.relation_type == member_of


def test_symmetric_type_merges_both_directions(ally_of):
    hero, first, second = canon("Héros"), canon("Alpha"), canon("Bêta")
    EntityRelationFactory(source=hero, target=second, relation_type=ally_of, note="sortante")
    EntityRelationFactory(source=first, target=hero, relation_type=ally_of, note="entrante")

    assert summary(grouped_relations(hero, reader_view=False)) == [
        ("Allié fictif de", Direction.SYMMETRIC, [("Alpha", "entrante"), ("Bêta", "sortante")])
    ]


@pytest.mark.parametrize("outgoing_first", [True, False])
def test_symmetric_pair_appears_once_with_the_outgoing_note(ally_of, outgoing_first):
    hero, friend = canon("Héros"), canon("Ami")
    pairs = [(hero, friend, "note sortante"), (friend, hero, "note entrante")]
    if not outgoing_first:
        pairs.reverse()
    for source, target, note in pairs:
        EntityRelationFactory(source=source, target=target, relation_type=ally_of, note=note)

    assert summary(grouped_relations(hero, reader_view=False)) == [
        ("Allié fictif de", Direction.SYMMETRIC, [("Ami", "note sortante")])
    ]
    assert summary(grouped_relations(friend, reader_view=False)) == [
        ("Allié fictif de", Direction.SYMMETRIC, [("Héros", "note entrante")])
    ]


def test_non_symmetric_pair_both_ways_gives_two_groups(member_of):
    hero, guild = canon("Héros"), canon("Guilde")
    EntityRelationFactory(source=hero, target=guild, relation_type=member_of)
    EntityRelationFactory(source=guild, target=hero, relation_type=member_of)

    assert summary(grouped_relations(hero, reader_view=False)) == [
        ("Compte parmi ses membres", Direction.INCOMING, [("Guilde", "")]),
        ("Membre fictif de", Direction.OUTGOING, [("Guilde", "")]),
    ]


def test_two_types_with_the_same_label_stay_two_groups():
    hero = canon("Héros")
    first = RelationTypeFactory(name="Autre type", inverse_name="Lié fictif à")
    second = RelationTypeFactory(name="Lié fictif à", inverse_name="Lien A")
    # ``second`` is met first (outgoing relations are read first): only the sort puts it last.
    EntityRelationFactory(source=hero, target=canon("Alpha"), relation_type=second)
    EntityRelationFactory(source=canon("Bêta"), target=hero, relation_type=first)

    groups = grouped_relations(hero, reader_view=False)

    assert [(group.label, group.relation_type) for group in groups] == [
        ("Lié fictif à", first),
        ("Lié fictif à", second),
    ]


def test_groups_and_entries_are_ordered():
    hero = canon("Héros")
    zeta = RelationTypeFactory(name="Zêta fictif", inverse_name="Inverse zêta")
    alpha = RelationTypeFactory(name="Alpha fictif", inverse_name="Inverse alpha")
    twin_a = canon("Jumeau")
    twin_b = canon("Jumeau")
    for target in (canon("Charlie"), twin_b, canon("Bravo"), twin_a):
        EntityRelationFactory(source=hero, target=target, relation_type=zeta)
    EntityRelationFactory(source=hero, target=canon("Delta"), relation_type=alpha)

    groups = grouped_relations(hero, reader_view=False)

    assert [group.label for group in groups] == ["Alpha fictif", "Zêta fictif"]
    assert [entry.entity for entry in groups[1].entries][-2:] == [twin_a, twin_b]
    assert [entry.entity.name for entry in groups[1].entries] == [
        "Bravo",
        "Charlie",
        "Jumeau",
        "Jumeau",
    ]


def test_entity_without_relation_has_no_group():
    hero = canon("Héros")
    EntityRelationFactory()

    assert grouped_relations(hero, reader_view=False) == []


def test_author_sees_every_status(member_of):
    hero = EntityFactory(name="Héros")
    for status in CanonStatus.values:
        EntityRelationFactory(
            source=hero,
            target=EntityFactory(name=f"Cible {status}", canon_status=status),
            relation_type=member_of,
        )

    (group,) = grouped_relations(hero, reader_view=False)

    assert len(group.entries) == len(CanonStatus.values)


@pytest.mark.parametrize("count", [1, 12])
def test_grouped_relations_query_count_is_constant(django_assert_num_queries, count):
    hero = canon("Héros")
    for index in range(count):
        relation_type = RelationTypeFactory()
        EntityRelationFactory(
            source=hero, target=canon(f"Cible {index}"), relation_type=relation_type
        )
        EntityRelationFactory(
            source=canon(f"Source {index}"), target=hero, relation_type=relation_type
        )

    for reader_view in (False, True):
        with django_assert_num_queries(2):
            groups = grouped_relations(hero, reader_view=reader_view)
            for group in groups:
                for entry in group.entries:
                    _ = (group.label, entry.note, entry.entity.name, entry.entity.category.name)

        assert len(groups) == 2 * count


# --------------------------------------------------------------------------------------------
# grouped_relations: reader view
# --------------------------------------------------------------------------------------------


def test_reader_never_sees_hidden_linked_entities(member_of, ally_of):
    hero = canon("Héros")
    for status in CanonStatus.values:
        EntityRelationFactory(
            source=hero,
            target=EntityFactory(name=f"Cible {status}", canon_status=status),
            relation_type=member_of,
        )
        EntityRelationFactory(
            source=EntityFactory(name=f"Source {status}", canon_status=status),
            target=hero,
            relation_type=member_of,
        )
        EntityRelationFactory(
            source=EntityFactory(name=f"Allié {status}", canon_status=status),
            target=hero,
            relation_type=ally_of,
        )

    assert summary(grouped_relations(hero, reader_view=True)) == [
        ("Allié fictif de", Direction.SYMMETRIC, [("Allié CANON", "")]),
        ("Compte parmi ses membres", Direction.INCOMING, [("Source CANON", "")]),
        ("Membre fictif de", Direction.OUTGOING, [("Cible CANON", "")]),
    ]


def test_group_with_only_hidden_entities_is_dropped_for_readers(member_of):
    hero = canon("Héros")
    EntityRelationFactory(source=hero, relation_type=member_of)  # DRAFT target.

    assert grouped_relations(hero, reader_view=True) == []
    assert len(grouped_relations(hero, reader_view=False)) == 1


def test_symmetric_pair_with_hidden_partner_is_dropped_for_readers(ally_of):
    hero, hidden = canon("Héros"), EntityFactory(name="Caché")
    EntityRelationFactory(source=hero, target=hidden, relation_type=ally_of)
    EntityRelationFactory(source=hidden, target=hero, relation_type=ally_of)

    assert grouped_relations(hero, reader_view=True) == []


@pytest.mark.parametrize("mode", [{"reader": True}, {"preview": True}])
def test_linked_entity_notes_raise_in_reader_modes(member_of, mode):
    hero = canon("Héros", author_notes=NOTES)
    EntityRelationFactory(
        source=hero, target=canon("Guilde", author_notes=NOTES), relation_type=member_of
    )
    EntityRelationFactory(
        source=canon("Recrue", author_notes=NOTES), target=hero, relation_type=member_of
    )
    entity = entity_queryset_for(make_request(**mode)).get(pk=hero.pk)

    groups = grouped_relations(entity, reader_view=True)

    assert len(groups) == 2
    for group in groups:
        (entry,) = group.entries
        with pytest.raises(FieldFetchBlocked):
            _ = entry.entity.author_notes


def test_linked_entity_notes_are_readable_by_authors(member_of):
    hero = canon("Héros")
    EntityRelationFactory(
        source=hero, target=canon("Guilde", author_notes=NOTES), relation_type=member_of
    )

    entity = entity_queryset_for(make_request()).get(pk=hero.pk)
    (group,) = grouped_relations(entity, reader_view=False)

    assert group.entries[0].entity.author_notes == NOTES


@pytest.mark.parametrize("status", [s for s in CanonStatus.values if s != CANON])
def test_hidden_starting_entity_gives_empty_lists_to_readers(member_of, located_in, status):
    hero = EntityFactory(canon_status=status)
    EntityRelationFactory(source=hero, target=canon("Guilde"), relation_type=member_of)
    EntityRelationFactory(source=hero, target=canon("Région"), relation_type=located_in)

    assert grouped_relations(hero, reader_view=True) == []
    assert hierarchy_breadcrumb(hero, reader_view=True) == []
    assert grouped_relations(hero, reader_view=False) != []
    assert hierarchy_breadcrumb(hero, reader_view=False) != []


def test_relation_note_is_visible_to_readers(member_of):
    hero = canon("Héros")
    EntityRelationFactory(
        source=hero, target=canon("Guilde"), relation_type=member_of, note="Recrue"
    )

    (group,) = grouped_relations(hero, reader_view=True)

    assert group.entries[0].note == "Recrue"


# --------------------------------------------------------------------------------------------
# hierarchy_breadcrumb
# --------------------------------------------------------------------------------------------


def chain(located_in, names, **kwargs):
    """Entities named ``names``, each located in the next one; returns them in that order."""
    entities = [canon(name, **kwargs) for name in names]
    for child, parent in itertools.pairwise(entities):
        EntityRelationFactory(source=child, target=parent, relation_type=located_in)
    return entities


def test_breadcrumb_goes_from_root_to_direct_parent(located_in):
    house, city, region, world = chain(located_in, ["Maison", "Ville", "Région", "Monde"])

    assert hierarchy_breadcrumb(house, reader_view=False) == [world, region, city]
    assert hierarchy_breadcrumb(world, reader_view=False) == []


def test_breadcrumb_ignores_non_hierarchical_relations(located_in, member_of):
    house, city = chain(located_in, ["Maison", "Ville"])
    EntityRelationFactory(source=city, target=canon("Guilde"), relation_type=member_of)

    assert hierarchy_breadcrumb(house, reader_view=False) == [city]


def test_breadcrumb_ignores_incoming_hierarchical_relations(located_in):
    _house, city = chain(located_in, ["Maison", "Ville"])

    assert hierarchy_breadcrumb(city, reader_view=False) == []


def test_breadcrumb_picks_the_smallest_relation_pk(located_in):
    house = canon("Maison")
    first, second = canon("Zêta"), canon("Alpha")
    EntityRelationFactory(source=house, target=first, relation_type=located_in)
    EntityRelationFactory(source=house, target=second, relation_type=located_in)

    assert hierarchy_breadcrumb(house, reader_view=False) == [first]


def test_breadcrumb_picks_the_smallest_pk_among_visible_parents(located_in):
    house = canon("Maison")
    hidden, visible = EntityFactory(name="Caché"), canon("Visible")
    EntityRelationFactory(source=house, target=hidden, relation_type=located_in)
    EntityRelationFactory(source=house, target=visible, relation_type=located_in)

    assert hierarchy_breadcrumb(house, reader_view=True) == [visible]
    assert hierarchy_breadcrumb(house, reader_view=False) == [hidden]


def test_breadcrumb_never_skips_a_hidden_ancestor(located_in):
    house, city, region, world = chain(located_in, ["Maison", "Ville", "Région", "Monde"])
    region.canon_status = CanonStatus.DRAFT
    region.save()

    assert hierarchy_breadcrumb(house, reader_view=True) == [city]
    assert hierarchy_breadcrumb(house, reader_view=False) == [world, region, city]


def test_breadcrumb_stops_on_a_cycle(located_in):
    first, second, third = chain(located_in, ["A", "B", "C"])
    EntityRelationFactory(source=third, target=first, relation_type=located_in)

    assert hierarchy_breadcrumb(first, reader_view=False) == [third, second]


def test_breadcrumb_stops_on_a_two_entity_cycle(located_in):
    first, second = chain(located_in, ["A", "B"])
    EntityRelationFactory(source=second, target=first, relation_type=located_in)

    assert hierarchy_breadcrumb(first, reader_view=False) == [second]
    assert hierarchy_breadcrumb(second, reader_view=False) == [first]


def test_breadcrumb_stops_on_a_cycle_that_does_not_include_the_start(located_in):
    start, first, second = chain(located_in, ["Départ", "A", "B"])
    EntityRelationFactory(source=second, target=first, relation_type=located_in)

    assert hierarchy_breadcrumb(start, reader_view=False) == [second, first]


def test_breadcrumb_is_limited_to_max_depth(located_in, django_assert_max_num_queries):
    entities = chain(located_in, [f"Niveau {index:02d}" for index in range(MAX_DEPTH + 5)])

    with django_assert_max_num_queries(2 * MAX_DEPTH):
        breadcrumb = hierarchy_breadcrumb(entities[0], reader_view=True)

    assert MAX_DEPTH == 20
    assert breadcrumb == list(reversed(entities[1 : MAX_DEPTH + 1]))


def test_breadcrumb_uses_at_most_two_queries_per_level(located_in, django_assert_num_queries):
    house, *_ = chain(located_in, ["Maison", "Ville", "Région"])

    # Two levels found, then one query to see that the root has no parent.
    with django_assert_num_queries(5):
        hierarchy_breadcrumb(house, reader_view=True)


@pytest.mark.parametrize("mode", [{"reader": True}, {"preview": True}])
def test_breadcrumb_entities_hide_their_notes_from_readers(located_in, mode):
    house, city = chain(located_in, ["Maison", "Ville"], author_notes=NOTES)
    entity = entity_queryset_for(make_request(**mode)).get(pk=house.pk)

    (parent,) = hierarchy_breadcrumb(entity, reader_view=True)

    assert parent == city
    with pytest.raises(FieldFetchBlocked):
        _ = parent.author_notes
