"""Access control of the vault pages (D-014)."""

from functools import wraps

from django.core.exceptions import PermissionDenied

from accounts.services.visibility import is_reader_view


def author_mode_required(view):
    """403 for readers **and** for authors in "Aperçu Lecteur".

    Unlike ``accounts.decorators.author_required`` (role only), this checks the display mode.
    It runs before the view, so an unknown slug also gives 403 in reader mode. Anonymous users
    never get here: ``LoginRequiredMiddleware`` redirects them first (D-012), and
    ``is_reader_view`` treats them as readers anyway.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if is_reader_view(request):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper
