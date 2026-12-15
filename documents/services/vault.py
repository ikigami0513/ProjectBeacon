"""Read-only selectors of the vault pages (SPEC.md §5, D-014).

The vault grid and detail pages are author-mode only: nothing here filters by visibility, the
views are guarded by :func:`documents.decorators.author_mode_required`.
"""

import re
from collections.abc import Iterable

from django.db.models import Count, Q, QuerySet

from documents.models import Document, DocumentTag


def clean_tag_slugs(values: Iterable[str]) -> list[str]:
    """Drop empty values and repeats, keeping the first-seen order."""
    cleaned: list[str] = []
    for value in values:
        value = value.strip()
        if value and value not in cleaned:
            cleaned.append(value)
    return cleaned


def search_documents(*, tag_slugs: Iterable[str] = (), query: str = "") -> QuerySet[Document]:
    """Documents carrying **every** tag of ``tag_slugs`` and matching ``query``.

    ``query`` is stripped and searched as a literal, case-insensitive expression in the title,
    the notes or a tag name. ``iregex`` is used instead of ``icontains``: with SQLite, ``LIKE``
    only folds ASCII case, whereas Python's ``re`` (backing ``REGEXP``) also folds "É" to "é".
    Accents stay significant. An unknown tag slug simply yields no result.

    Both tag conditions go through a ``pk__in`` subquery, so results are distinct without
    ``DISTINCT``. The tag filter counts the matching tags instead of adding one join per tag:
    SQLite refuses more than 64 tables in a join. Tags are prefetched so the number of
    queries does not depend on the number of documents. ``Document.Meta.ordering`` is kept.
    """
    documents = Document.objects.prefetch_related("tags")
    slugs = clean_tag_slugs(tag_slugs)
    if slugs:
        carrying_all = (
            Document.objects.filter(tags__slug__in=slugs)
            .order_by()
            .values("pk")
            .annotate(matches=Count("tags"))
            .filter(matches=len(slugs))
            .values("pk")
        )
        documents = documents.filter(pk__in=carrying_all)
    query = query.strip()
    if query:
        pattern = re.escape(query)
        tagged = Document.objects.filter(tags__name__iregex=pattern).values("pk")
        documents = documents.filter(
            Q(title__iregex=pattern) | Q(notes__iregex=pattern) | Q(pk__in=tagged)
        )
    return documents


def list_tags() -> QuerySet[DocumentTag]:
    """Every tag, in ``DocumentTag.Meta.ordering``, for the filter form."""
    return DocumentTag.objects.all()


def vault_document_queryset() -> QuerySet[Document]:
    """Queryset of the detail page, with its uploader and tags loaded up front."""
    return Document.objects.select_related("uploaded_by").prefetch_related("tags")
