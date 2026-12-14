"""Admin site restricted to staff authors."""

from unfold.sites import UnfoldAdminSite

from accounts.services.visibility import can_access_admin


class BeaconAdminSite(UnfoldAdminSite):
    """Unfold admin site; readers are refused even when ``is_staff`` is set."""

    def has_permission(self, request):
        return super().has_permission(request) and can_access_admin(request.user)
