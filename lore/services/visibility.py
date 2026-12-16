"""Reader-safe entity querysets (D-002).

The consultation mode comes from :func:`accounts.services.visibility.is_reader_view`; this module
turns it into entity filters. In reader view (role ``READER`` or an author in "Aperçu Lecteur"):

- only ``CANON`` entities are returned;
- ``author_notes`` is deferred **and** the queryset uses ``FETCH_RAISE``, so reading the attribute
  raises ``FieldFetchBlocked`` instead of silently reloading it from the database. ``defer()``
  alone protects nothing. ``category``, ``cover_document`` and ``created_by`` are loaded with
  ``select_related`` because ``FETCH_RAISE`` also blocks unloaded foreign keys;
- the private ``notes`` of ``cover_document`` are deferred the same way (D-014).

Templates should display notes through :func:`visible_author_notes`, which never reads the field
in reader view.

Known limits (reader-facing code must respect them, nothing enforces them):

- ``FETCH_RAISE`` does not cover ``.values()`` / ``.values_list()`` (without arguments they include
  ``author_notes``), ``.raw()``, nor ``refresh_from_db(fields=["author_notes"])``. ``.defer(None)``
  and chained ``.only(...)`` calls undo the deferral. Never use them to reach private notes.
- ``entity.documents`` is not protected: its rows carry ``Document.notes``, which a reader must
  never see (D-014). Defer them before handing the gallery to a reader-facing template.
- Filtering, searching or ordering on ``author_notes`` leaks its content through the results:
  forbidden in reader view.
- Reverse relations (``category.entities``, ``tag.entities``, ``document.entities``,
  ``document.cover_for_entities``, ``user.created_entities``…) are not filtered: pass them through
  :func:`visible_entities` first.
- Saving an instance obtained in reader view keeps the notes (Django only updates loaded fields);
  never blank ``entity.author_notes`` on the instance to hide it. ``full_clean()`` reads every
  field, so it raises on such an instance: edit forms must load the entity without this filter.
"""

from django.db import models
from django.http import HttpRequest

from accounts.services.visibility import is_reader_view
from lore.models import CanonStatus, Entity


def visible_entities(
    queryset: models.QuerySet[Entity], *, reader_view: bool
) -> models.QuerySet[Entity]:
    """Restrict ``queryset`` to what the consultation mode may see (see the module docstring)."""
    if not reader_view:
        return queryset
    return (
        queryset.filter(canon_status=CanonStatus.CANON)
        .select_related("category", "cover_document", "created_by")
        .defer("author_notes", "cover_document__notes")
        .fetch_mode(models.FETCH_RAISE)
    )


def entity_queryset_for(request: HttpRequest) -> models.QuerySet[Entity]:
    """All entities ``request`` may see."""
    return visible_entities(Entity.objects.all(), reader_view=is_reader_view(request))


def visible_author_notes(entity: Entity, *, reader_view: bool) -> str:
    """The notes to display: ``""`` in reader view, without ever reading the field."""
    if reader_view:
        return ""
    return entity.author_notes
