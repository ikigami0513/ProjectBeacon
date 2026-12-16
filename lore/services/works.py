"""Filtering the encyclopedia by work (SPEC.md §6.1, §11, §12).

A work has no canon status: readers see every work, and only the entities attached to it are
filtered, always through :func:`lore.services.visibility.visible_entities`.
``WorkAppearance.work_notes_markdown`` is shown to readers (D-016); the private ``notes`` of a
work's ``cover_document`` never are (D-014).

As in :mod:`lore.services.relations`, the status of a starting entity is read from the instance:
views must pass an entity freshly loaded through
:func:`lore.services.visibility.entity_queryset_for`.
"""

from django.db import models

from lore.models import CanonStatus, Entity, Work, WorkAppearance
from lore.services.visibility import visible_entities


def entities_in_work(
    queryset: models.QuerySet[Entity], work: Work | None, *, reader_view: bool
) -> models.QuerySet[Entity]:
    """Restrict ``queryset`` to the visible entities appearing in ``work``.

    ``work=None`` means the whole universe: only the visibility filter applies. The subquery
    adds no duplicates; those already produced by joins in ``queryset`` are the caller's to remove
    (``distinct()``).
    """
    if work is not None:
        queryset = queryset.filter(
            pk__in=WorkAppearance.objects.filter(work=work).values("entity_id")
        )
    return visible_entities(queryset, reader_view=reader_view)


def work_appearances(entity: Entity, *, reader_view: bool) -> list[WorkAppearance]:
    """Appearances of ``entity``, ordered by work title then ``pk``, in one query.

    ``work`` and ``work.cover_document`` are preloaded. ``appearance.entity`` is not: the caller
    already has the entity (in reader view, reading it raises ``FieldFetchBlocked``). In reader
    view, an entity that is not ``CANON`` has no appearances and the cover document's ``notes``
    are deferred with ``FETCH_RAISE``.
    """
    if reader_view and entity.canon_status != CanonStatus.CANON:
        return []
    # Built from the model manager, not ``entity.work_appearances``, so nothing is inherited
    # from the instance passed in.
    queryset = (
        WorkAppearance.objects.filter(entity_id=entity.pk)
        .select_related("work", "work__cover_document")
        .order_by("work__title", "pk")
    )
    if reader_view:
        queryset = queryset.defer("work__cover_document__notes").fetch_mode(models.FETCH_RAISE)
    return list(queryset)
