"""Class-based view mixins based on the visibility service."""

from django.contrib.auth.mixins import AccessMixin

from accounts.services.visibility import is_author


class AuthorRequiredMixin(AccessMixin):
    """Anonymous → login page (with ``next``); authenticated non-author → 403.

    Checks the role, not the display mode: an author in "Aperçu Lecteur" passes.
    """

    raise_exception = False

    def dispatch(self, request, *args, **kwargs):
        if not is_author(request.user):
            # AccessMixin redirects anonymous users to the login page and raises
            # PermissionDenied for authenticated ones.
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)
