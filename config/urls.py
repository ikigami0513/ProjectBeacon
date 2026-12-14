"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    # Placeholder home page, replaced by the dashboard in ticket 082.
    path("", TemplateView.as_view(template_name="home.html"), name="home"),
    path("accounts/", include("accounts.urls")),
    path("admin/", admin.site.urls),
]

if "django_browser_reload" in settings.INSTALLED_APPS:
    urlpatterns.append(path("__reload__/", include("django_browser_reload.urls")))

if settings.DEBUG:
    # Development only: production media serving is decided in ticket 090.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
