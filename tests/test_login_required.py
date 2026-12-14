"""D-012: every named route without arguments redirects anonymous users to the login page.

Only the explicit allow-list below escapes the rule. A new route is covered automatically.
Routes go to ``LOGIN_URL``, except AdminSite's own views, which Django sends to the admin
login page.
"""

import pytest
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import resolve_url
from django.urls import URLPattern, URLResolver, get_resolver, resolve, reverse

# Views marked @login_not_required on purpose (D-012).
PUBLIC_ROUTES = frozenset({"accounts:login", "admin:login"})
# Development-only URLs, not installed under the test settings.
SKIPPED_NAMESPACES = frozenset({"django_browser_reload"})


def iter_named_routes(patterns, namespace: str = ""):
    """Yield the fully qualified name of every route that takes no argument."""
    for entry in patterns:
        if isinstance(entry, URLResolver):
            if entry.pattern.regex.groups:
                continue
            prefix = namespace
            if entry.namespace:
                prefix = f"{namespace}{entry.namespace}:"
            yield from iter_named_routes(entry.url_patterns, prefix)
        elif isinstance(entry, URLPattern) and entry.name and not entry.pattern.regex.groups:
            yield f"{namespace}{entry.name}"


def protected_routes() -> list[str]:
    return sorted(
        name
        for name in set(iter_named_routes(get_resolver().url_patterns))
        if name not in PUBLIC_ROUTES and name.split(":")[0] not in SKIPPED_NAMESPACES
    )


def expected_login_url(url: str) -> str:
    """Same rule as LoginRequiredMiddleware: the view's ``login_url``, else ``LOGIN_URL``.

    Only AdminSite's own views set ``login_url`` (to the admin login page, also public).
    """
    login_url = getattr(resolve(url).func, "login_url", None) or settings.LOGIN_URL
    assert resolve_url(login_url) in {
        resolve_url(settings.LOGIN_URL),
        reverse("admin:login"),
    }, f"{url} redirects to an unexpected login page: {login_url}"
    return login_url


def test_route_discovery_finds_known_routes():
    routes = protected_routes()

    assert {"home", "accounts:logout", "accounts:reader_preview", "admin:index"} <= set(routes)
    assert not PUBLIC_ROUTES & set(routes)


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("name", protected_routes())
def test_anonymous_is_redirected_to_login(client, name, method):
    url = reverse(name)

    response = getattr(client, method)(url)

    assert response.status_code == 302, name
    assert response["Location"] == redirect_to_login(url, expected_login_url(url))["Location"]


@pytest.mark.django_db
@pytest.mark.parametrize("name", sorted(PUBLIC_ROUTES))
def test_public_routes_are_reachable_anonymously(client, name):
    assert client.get(reverse(name)).status_code == 200
