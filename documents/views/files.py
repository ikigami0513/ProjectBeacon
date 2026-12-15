"""Authenticated, read-only routes serving vault files (D-012, D-014).

Every logged-in user gets the same response whatever their view mode: originals and thumbnails
are shown to readers on ``CANON`` pages. No HTML, no ``notes``, no ``.url``.
"""

from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.cache import get_conditional_response
from django.views.decorators.http import require_safe

from documents.models import Document
from documents.services.files import FileUnavailable, ServedFile, get_original, get_thumbnail

# The URL never changes when a file is replaced: always revalidate, never share between users.
CACHE_CONTROL = "private, no-cache"


def _set_common_headers(response: HttpResponse, served: ServedFile) -> HttpResponse:
    response["ETag"] = served.etag
    response["Cache-Control"] = CACHE_CONTROL
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _respond(request, served: ServedFile) -> HttpResponse:
    not_modified = get_conditional_response(request, etag=served.etag)
    if not_modified is not None:
        return _set_common_headers(not_modified, served)
    try:
        handle = served.open()
    except FileUnavailable as error:
        raise Http404 from error
    response = FileResponse(
        handle,
        as_attachment=served.as_attachment,
        filename=served.filename,
        content_type=served.content_type,
    )
    return _set_common_headers(response, served)


@require_safe
def document_file(request, slug: str) -> HttpResponse:
    """Original file; ``?download=1`` forces a download of inline images."""
    document = get_object_or_404(Document, slug=slug)
    try:
        served = get_original(document, download=request.GET.get("download") == "1")
    except FileUnavailable as error:
        raise Http404 from error
    return _respond(request, served)


@require_safe
def document_thumbnail(request, slug: str) -> HttpResponse:
    """WebP thumbnail, generated on first request; 404 for SVG and non-images."""
    document = get_object_or_404(Document, slug=slug)
    try:
        served = get_thumbnail(document)
    except FileUnavailable as error:
        raise Http404 from error
    return _respond(request, served)
