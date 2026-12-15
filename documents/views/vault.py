"""Vault grid and detail pages, author mode only (D-014). Read-only."""

from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from documents.decorators import author_mode_required
from documents.services.thumbnails import RASTER_EXTENSIONS
from documents.services.vault import (
    clean_tag_slugs,
    list_tags,
    search_documents,
    vault_document_queryset,
)

PAGE_SIZE = 24


@require_safe
@author_mode_required
def vault_list(request) -> HttpResponse:
    """Paginated grid; ``?tag=`` (repeatable, AND) and ``?q=`` narrow the results."""
    tag_slugs = clean_tag_slugs(request.GET.getlist("tag"))
    query = request.GET.get("q", "").strip()
    documents = search_documents(tag_slugs=tag_slugs, query=query)
    # get_page never raises: an invalid or out-of-range page falls back to a valid one.
    page_obj = Paginator(documents, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "documents/vault_list.html",
        {
            "page_obj": page_obj,
            "documents": page_obj.object_list,
            "tags": list_tags(),
            "selected_tags": tag_slugs,
            "query": query,
            "is_filtered": bool(tag_slugs or query),
            "raster_extensions": RASTER_EXTENSIONS,
        },
    )


@require_safe
@author_mode_required
def vault_detail(request, slug: str) -> HttpResponse:
    """Document detail, including its author-only ``notes``."""
    document = get_object_or_404(vault_document_queryset(), slug=slug)
    return render(
        request,
        "documents/vault_detail.html",
        {"document": document, "raster_extensions": RASTER_EXTENSIONS},
    )
