"""Root URL configuration.

Media files are never served from ``MEDIA_URL``: vault files go through the authenticated
``documents`` routes (D-012, D-014).
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    # Placeholder home page, replaced by the dashboard in ticket 082.
    path("", TemplateView.as_view(template_name="home.html"), name="home"),
    path("accounts/", include("accounts.urls")),
    path("documents/", include("documents.urls")),
    path("admin/", admin.site.urls),
]

if "django_browser_reload" in settings.INSTALLED_APPS:
    urlpatterns.append(path("__reload__/", include("django_browser_reload.urls")))
