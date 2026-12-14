"""View decorators based on the visibility service."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from accounts.services.visibility import is_author


def author_required(view):
    """Anonymous → login page (with ``next``); authenticated non-author → 403.

    Checks the role, not the display mode: an author in "Aperçu Lecteur" passes.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not is_author(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper
