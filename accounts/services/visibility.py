"""Single source of truth for the consultation mode of a request (D-002, D-012).

Every app filters its content through :func:`is_reader_view`; write access is decided by
:func:`is_author` (the *role*), never by the display mode: an author in "Aperçu Lecteur" keeps
their write rights.
"""

from django.core.exceptions import PermissionDenied
from django.db import models
from django.http import HttpRequest

from accounts.models import User

READER_PREVIEW_SESSION_KEY = "reader_preview"


class ViewMode(models.TextChoices):
    AUTHOR = "AUTHOR", "Auteur"
    READER = "READER", "Lecteur"
    READER_PREVIEW = "READER_PREVIEW", "Aperçu Lecteur"


def is_author(user) -> bool:
    """Authenticated, active, and either an author or a superuser."""
    if user is None or not user.is_authenticated or not user.is_active:
        return False
    return user.is_superuser or user.role == User.Role.AUTHOR


def get_view_mode(request: HttpRequest) -> ViewMode:
    """Author mode for authors (unless previewing); anything else gets the reader mode.

    Anonymous users never reach a view (D-012); treating them as readers is defence in depth.
    """
    if not is_author(getattr(request, "user", None)):
        return ViewMode.READER
    session = getattr(request, "session", None)
    if session is not None and session.get(READER_PREVIEW_SESSION_KEY):
        return ViewMode.READER_PREVIEW
    return ViewMode.AUTHOR


def is_reader_view(request: HttpRequest) -> bool:
    """``True`` when the request must only see reader-visible content."""
    return get_view_mode(request) in {ViewMode.READER, ViewMode.READER_PREVIEW}


def set_reader_preview(request: HttpRequest, enabled: bool) -> None:
    """Toggle "Aperçu Lecteur" for the current session. Authors only."""
    if not is_author(getattr(request, "user", None)):
        raise PermissionDenied
    if enabled:
        request.session[READER_PREVIEW_SESSION_KEY] = True
    else:
        request.session.pop(READER_PREVIEW_SESSION_KEY, None)


def can_access_admin(user) -> bool:
    """Only staff authors may use ``/admin/``."""
    return is_author(user) and user.is_staff
