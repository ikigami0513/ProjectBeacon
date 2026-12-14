"""Front-end foundation (ticket 001): base layout, navigation, vendored assets, Unfold."""

import hashlib
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from accounts.tests.factories import UserFactory

VENDOR_DIR = Path(settings.BASE_DIR) / "static" / "vendor"
NAV_LABELS = ["Accueil", "Encyclopédie", "Chronologie", "Cartes", "Langues", "Documents"]

pytestmark = pytest.mark.django_db


class AssetCollector(HTMLParser):
    """Collect the URLs loaded by <script src> and <link href>."""

    def __init__(self):
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "script" and attributes.get("src"):
            self.urls.append(attributes["src"])
        elif tag == "link" and attributes.get("href"):
            self.urls.append(attributes["href"])


def asset_urls(html: str) -> list[str]:
    collector = AssetCollector()
    collector.feed(html)
    return collector.urls


@pytest.fixture
def home_html(client):
    response = client.get(reverse("home"))
    assert response.status_code == 200
    return response.content.decode()


@pytest.mark.parametrize("client_fixture", ["client", "author_client", "reader_client"])
def test_home_renders_for_everyone(request, client_fixture):
    response = request.getfixturevalue(client_fixture).get(reverse("home"))

    assert response.status_code == 200
    assert '<html lang="fr">' in response.content.decode()


def test_navigation_labels_are_french(home_html):
    for label in NAV_LABELS:
        assert f">{label}</a>" in home_html


def test_no_external_assets(home_html):
    urls = asset_urls(home_html)

    assert urls, "the page should load at least one asset"
    assert [url for url in urls if re.match(r"^(https?:)?//", url)] == []


def test_htmx_is_served_locally(home_html):
    assert "/static/vendor/htmx/2.0.11/htmx.min.js" in asset_urls(home_html)


def test_theme_scripts_and_css_are_loaded(home_html):
    urls = asset_urls(home_html)

    assert "/static/js/theme-init.js" in urls
    assert "/static/js/theme-toggle.js" in urls
    assert any(url.startswith("/static/css/dist/styles.css") for url in urls)


def test_theme_init_runs_before_stylesheet(home_html):
    urls = asset_urls(home_html)
    css = next(i for i, url in enumerate(urls) if "styles.css" in url)

    assert urls.index("/static/js/theme-init.js") < css


def test_leaflet_is_not_loaded_by_default(home_html):
    assert "leaflet" not in home_html


def test_htmx_requests_carry_csrf_token(home_html):
    assert re.search(r"hx-headers='\{\"X-CSRFToken\": \"[A-Za-z0-9]+\"\}'", home_html)


def test_theme_toggle_is_present_and_labelled(home_html):
    assert "data-theme-toggle" in home_html
    assert 'data-label-to-dark="Passer au thème sombre"' in home_html
    assert 'data-label-to-light="Passer au thème clair"' in home_html


def test_no_inline_scripts(home_html):
    """Every script has a src: keeps a strict Content-Security-Policy possible (D-011)."""
    assert re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", home_html) == []


def test_admin_link_shown_to_staff(client):
    client.force_login(UserFactory(is_staff=True))

    assert reverse("admin:index") in client.get(reverse("home")).content.decode()


@pytest.mark.parametrize("client_fixture", ["client", "author_client", "reader_client"])
def test_admin_link_hidden_from_non_staff(request, client_fixture):
    response = request.getfixturevalue(client_fixture).get(reverse("home"))

    assert reverse("admin:index") not in response.content.decode()


def test_leaflet_assets_include_is_local():
    template = Path(settings.BASE_DIR) / "templates" / "includes" / "leaflet_assets.html"
    content = template.read_text(encoding="utf-8")

    assert "vendor/leaflet/1.9.4/leaflet.js" in content
    assert "vendor/leaflet/1.9.4/leaflet.css" in content
    assert "http" not in content


def _declared_vendor_files() -> dict[str, str]:
    table = (VENDOR_DIR / "VERSIONS.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^\| `([^`]+)` \|[^|]+\|[^|]+\| `([0-9a-f]{64})` \|$", table, re.M))


def test_vendor_files_match_declared_checksums():
    declared = _declared_vendor_files()

    assert declared, "VERSIONS.md lists no file"
    for relative, checksum in declared.items():
        path = VENDOR_DIR / relative
        assert path.is_file(), f"missing vendor file: {relative}"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == checksum, relative


def test_every_vendor_file_is_declared():
    on_disk = {
        path.relative_to(VENDOR_DIR).as_posix()
        for path in VENDOR_DIR.rglob("*")
        if path.is_file() and path.name != "VERSIONS.md"
    }

    assert on_disk == set(_declared_vendor_files())


def test_unfold_admin_is_branded(client):
    response = client.get(reverse("admin:login"))

    assert "ProjectBeacon" in response.content.decode()
