"""Reader-safe reading of the typed relation graph (SPEC.md §6.1, §12).

Linked entities are always loaded through :func:`lore.services.visibility.visible_entities`, never
through ``select_related("source")`` / ``select_related("target")``, which would bypass the
``CANON`` filter and load ``author_notes``. Relations are only read for their ids, ``note`` and
``relation_type`` (always preloaded: ``FETCH_RAISE`` propagates to relations reached from an entity
loaded in reader view). The ``note`` of a relation is not private and is shown to readers.

In reader view, a starting entity that is not ``CANON`` has no relations and no breadcrumb. Its
status is read from the instance, without a query: views must pass an entity freshly loaded through
:func:`lore.services.visibility.entity_queryset_for`, never one kept from an earlier request.
"""

from dataclasses import dataclass
from enum import StrEnum

from django.db.models import Q

from lore.models import CanonStatus, Entity, EntityRelation, RelationType
from lore.services.visibility import visible_entities

MAX_DEPTH = 20


class Direction(StrEnum):
    OUTGOING = "outgoing"  # The entity is the source: ``relation_type.name``.
    INCOMING = "incoming"  # The entity is the target: ``relation_type.inverse_name``.
    SYMMETRIC = "symmetric"  # ``name == inverse_name``: both directions in one group.


@dataclass(frozen=True)
class RelatedEntry:
    entity: Entity
    note: str


@dataclass(frozen=True)
class RelationGroup:
    label: str
    relation_type: RelationType
    direction: Direction
    entries: tuple[RelatedEntry, ...]


def _hidden_start(entity: Entity, *, reader_view: bool) -> bool:
    return reader_view and entity.canon_status != CanonStatus.CANON


def _visible_by_pk(pks, *, reader_view: bool) -> dict[int, Entity]:
    queryset = visible_entities(
        Entity.objects.filter(pk__in=pks).select_related("category"), reader_view=reader_view
    )
    return {entity.pk: entity for entity in queryset}


def grouped_relations(entity: Entity, *, reader_view: bool) -> list[RelationGroup]:
    """Relations of ``entity`` grouped by type and direction, in two queries at most.

    Groups are ordered by label then type ``pk``; entries by entity name then ``pk``. For a
    symmetric type, an entity linked both ways appears once, with the outgoing relation's note.
    """
    if _hidden_start(entity, reader_view=reader_view):
        return []
    relations = list(
        EntityRelation.objects.filter(Q(source_id=entity.pk) | Q(target_id=entity.pk))
        .exclude(source_id=entity.pk, target_id=entity.pk)
        .select_related("relation_type")
        .order_by("pk")
    )
    if not relations:
        return []
    linked = _visible_by_pk(
        {
            relation.target_id if relation.source_id == entity.pk else relation.source_id
            for relation in relations
        },
        reader_view=reader_view,
    )

    # Outgoing relations first, so a symmetric pair keeps the outgoing note.
    relations.sort(key=lambda relation: relation.source_id != entity.pk)
    groups: dict[tuple[int, Direction], dict[int, RelatedEntry]] = {}
    types: dict[int, RelationType] = {}
    for relation in relations:
        relation_type = relation.relation_type
        outgoing = relation.source_id == entity.pk
        other_pk = relation.target_id if outgoing else relation.source_id
        if other_pk not in linked:
            continue
        if relation_type.name == relation_type.inverse_name:
            direction = Direction.SYMMETRIC
        else:
            direction = Direction.OUTGOING if outgoing else Direction.INCOMING
        types[relation_type.pk] = relation_type
        entries = groups.setdefault((relation_type.pk, direction), {})
        entries.setdefault(other_pk, RelatedEntry(entity=linked[other_pk], note=relation.note))

    result = []
    for (type_pk, direction), entries in groups.items():
        relation_type = types[type_pk]
        label = (
            relation_type.inverse_name if direction == Direction.INCOMING else relation_type.name
        )
        ordered = sorted(entries.values(), key=lambda entry: (entry.entity.name, entry.entity.pk))
        result.append(RelationGroup(label, relation_type, direction, tuple(ordered)))
    result.sort(key=lambda group: (group.label, group.relation_type.pk))
    return result


def hierarchy_breadcrumb(entity: Entity, *, reader_view: bool) -> list[Entity]:
    """Ancestors of ``entity`` through hierarchical relations, from the root to the direct parent.

    The target of an outgoing hierarchical relation is the parent. With several parents, the
    visible one with the smallest relation ``pk`` wins; when no parent is visible the breadcrumb
    stops there (a hidden ancestor is never skipped). Stops on a cycle and after ``MAX_DEPTH``
    levels; two queries per level at most.
    """
    if _hidden_start(entity, reader_view=reader_view):
        return []
    ancestors: list[Entity] = []
    seen = {entity.pk}
    current_pk = entity.pk
    while len(ancestors) < MAX_DEPTH:
        parent_pks = list(
            EntityRelation.objects.filter(source_id=current_pk, relation_type__is_hierarchical=True)
            .order_by("pk")
            .values_list("target_id", flat=True)
        )
        if not parent_pks:
            break
        visible = _visible_by_pk(parent_pks, reader_view=reader_view)
        parent = next((visible[pk] for pk in parent_pks if pk in visible), None)
        if parent is None or parent.pk in seen:
            break
        seen.add(parent.pk)
        ancestors.append(parent)
        current_pk = parent.pk
    ancestors.reverse()
    return ancestors
