from django.apps import AppConfig


class ThemeConfig(AppConfig):
    """Presentation-only app: Tailwind CSS sources and build (no models, imports no project app)."""

    name = "theme"
    verbose_name = "Thème"
