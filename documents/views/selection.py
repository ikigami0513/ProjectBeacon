"""ZIP download of the vault grid selection, author mode only (D-014, D-015)."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import FileResponse, HttpResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from documents.decorators import author_mode_required
from documents.services.selection import build_selection_zip


@require_POST
@author_mode_required
def selection_zip(request) -> HttpResponse:
    """Send the checked documents (``document`` = slug, repeatable) as ``documents.zip``.

    An empty or oversized selection redirects to the grid with an error message.
    """
    try:
        archive = build_selection_zip(request.POST.getlist("document"))
    except ValidationError as error:
        for message in error.messages:
            messages.error(request, message)
        return redirect("documents:list")
    # FileResponse streams the buffer itself instead of copying it like HttpResponse would.
    response = FileResponse(
        archive,
        as_attachment=True,
        filename="documents.zip",
        content_type="application/zip",
    )
    response["Cache-Control"] = "private, no-store"
    return response
