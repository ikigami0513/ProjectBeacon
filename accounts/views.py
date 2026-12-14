"""Thin views of ``accounts``."""

from django.contrib import messages
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import author_required
from accounts.services.visibility import set_reader_preview


@require_POST
@author_required
def reader_preview(request):
    """Turn "Aperçu Lecteur" on (``enabled=1``) or off, then go back to ``next``."""
    enabled = request.POST.get("enabled") == "1"
    set_reader_preview(request, enabled)
    messages.success(request, "Aperçu Lecteur activé" if enabled else "Aperçu Lecteur désactivé")
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect("home")
