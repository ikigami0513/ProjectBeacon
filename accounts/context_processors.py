"""Expose the consultation mode to every template."""

from accounts.services.visibility import (
    can_access_admin,
    get_view_mode,
    is_author,
    is_reader_view,
)


def visibility(request):
    user = getattr(request, "user", None)
    return {
        "view_mode": get_view_mode(request),
        "is_reader_view": is_reader_view(request),
        "is_author": is_author(user),
        "can_access_admin": can_access_admin(user),
    }
