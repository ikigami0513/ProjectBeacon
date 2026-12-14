"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    # Development only: production media serving is decided in ticket 090.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
