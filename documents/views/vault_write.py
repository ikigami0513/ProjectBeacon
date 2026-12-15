"""Vault write pages, author mode only (D-015)."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from documents.decorators import author_mode_required
from documents.forms import DocumentUploadForm
from documents.services.vault_write import create_document


@require_http_methods(["GET", "HEAD", "POST"])
@author_mode_required
def vault_upload(request) -> HttpResponse:
    """Quick upload form; a valid submission redirects to the new document's page."""
    if request.method == "POST":
        form = DocumentUploadForm(request.POST, request.FILES)
        if form.is_valid():
            data = form.cleaned_data
            try:
                document = create_document(
                    title=data["title"],
                    file=data["file"],
                    tags=data["tags"],
                    notes=data["notes"],
                    uploaded_by=request.user,
                )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, "Document ajouté.")
                return redirect("documents:detail", slug=document.slug)
    else:
        form = DocumentUploadForm()
    return render(request, "documents/vault_upload.html", {"form": form})
