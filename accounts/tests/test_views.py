import re

import pytest
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.backends.db import SessionStore
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.urls import reverse
from django.views import View

from accounts.decorators import author_required
from accounts.mixins import AuthorRequiredMixin
from accounts.services.visibility import READER_PREVIEW_SESSION_KEY
from accounts.tests.factories import DEFAULT_PASSWORD, UserFactory

pytestmark = pytest.mark.django_db

LOGIN_URL = reverse("accounts:login")
PREVIEW_URL = reverse("accounts:reader_preview")


# --------------------------------------------------------------------------------------------
# Login / logout
# --------------------------------------------------------------------------------------------


def test_login_page_renders_in_french_for_anonymous(client):
    response = client.get(LOGIN_URL)

    html = response.content.decode()
    assert response.status_code == 200
    assert "Connexion</h1>" in html
    assert "Se connecter" in html
    assert "Mot de passe" in html


def test_login_page_hides_navigation_links(client):
    html = client.get(LOGIN_URL).content.decode()

    assert ">Encyclopédie</a>" not in html
    assert "Se déconnecter" not in html


def test_valid_login_redirects_home(client, author_user):
    response = client.post(LOGIN_URL, {"username": "author", "password": DEFAULT_PASSWORD})

    assert response.status_code == 302
    assert response["Location"] == reverse("home")


def test_valid_login_redirects_to_next(client, author_user):
    response = client.post(
        f"{LOGIN_URL}?next=/admin/",
        {"username": "author", "password": DEFAULT_PASSWORD, "next": "/admin/"},
    )

    assert response.status_code == 302
    assert response["Location"] == "/admin/"


NEXT_FIELD = '<input type="hidden" name="next" value="/protected/?x=1">'


def test_login_form_carries_next(client):
    html = client.get(f"{LOGIN_URL}?next=/protected/%3Fx%3D1").content.decode()

    assert NEXT_FIELD in html


def test_failed_login_keeps_next(client, author_user):
    response = client.post(
        f"{LOGIN_URL}?next=/protected/%3Fx%3D1",
        {"username": "author", "password": "wrong", "next": "/protected/?x=1"},
    )

    assert response.status_code == 200
    assert NEXT_FIELD in response.content.decode()


def test_login_ignores_external_next(client, author_user):
    response = client.post(
        LOGIN_URL,
        {"username": "author", "password": DEFAULT_PASSWORD, "next": "https://evil.example/"},
    )

    assert response["Location"] == reverse("home")


def test_invalid_login_shows_french_error(client, author_user):
    response = client.post(LOGIN_URL, {"username": "author", "password": "wrong"})

    assert response.status_code == 200
    assert "Saisissez un nom d’utilisateur et un mot de passe valides" in (
        response.content.decode()
    )


def test_invalid_login_error_is_an_alert_and_keeps_username(client, author_user):
    html = client.post(LOGIN_URL, {"username": "author", "password": "wrong"}).content.decode()

    alert = re.search(r'<div role="alert"[^>]*>(.*?)</div>', html, re.S)
    assert alert
    assert "Saisissez un nom d’utilisateur" in alert.group(1)
    assert re.search(
        r'<input type="text"\s+name="username"\s+id="id_username"\s+value="author"', html
    )
    password = re.search(r'<input type="password"[^>]*>', html).group(0)
    assert "value=" not in password


def test_missing_fields_show_field_errors(client):
    html = client.post(LOGIN_URL, {"username": "", "password": ""}).content.decode()

    assert 'id="id_username-errors"' in html
    assert 'id="id_password-errors"' in html
    assert "Ce champ est obligatoire." in html


def test_login_fields_are_hand_written_with_autocomplete(client):
    html = client.get(LOGIN_URL).content.decode()

    username = re.search(r'<input type="text"[^>]*>', html).group(0)
    password = re.search(r'<input type="password"[^>]*>', html).group(0)
    assert 'autocomplete="username"' in username
    assert "required" in username
    assert "autofocus" in username
    assert 'value=""' in username
    assert 'autocomplete="current-password"' in password
    assert "required" in password


def test_login_page_has_no_signup_or_password_reset_link(client):
    html = client.get(LOGIN_URL).content.decode().lower()

    assert "inscri" not in html
    assert "oublié" not in html
    assert "password_reset" not in html


def test_logout_rejects_get(author_client):
    assert author_client.get(reverse("accounts:logout")).status_code == 405


def test_logout_post_redirects_to_login(author_client):
    response = author_client.post(reverse("accounts:logout"))

    assert response.status_code == 302
    assert response["Location"] == LOGIN_URL
    assert author_client.get(reverse("home")).status_code == 302


# --------------------------------------------------------------------------------------------
# Reader preview toggle
# --------------------------------------------------------------------------------------------


def test_author_enables_and_disables_preview(author_client):
    response = author_client.post(PREVIEW_URL, {"enabled": "1", "next": "/somewhere/"})

    assert response.status_code == 302
    assert response["Location"] == "/somewhere/"
    assert author_client.session[READER_PREVIEW_SESSION_KEY] is True

    author_client.post(PREVIEW_URL, {"enabled": "0"})
    assert READER_PREVIEW_SESSION_KEY not in author_client.session


@pytest.mark.parametrize(
    ("enabled", "expected"), [("1", "Aperçu Lecteur activé"), ("0", "Aperçu Lecteur désactivé")]
)
def test_toggle_message_is_shown_on_next_page(author_client, enabled, expected):
    response = author_client.post(PREVIEW_URL, {"enabled": enabled, "next": "/"}, follow=True)

    html = response.content.decode()
    assert response.redirect_chain == [("/", 302)]
    messages_block = re.search(r'<div role="status"[^>]*>(.*?)</div>', html, re.S)
    assert messages_block
    assert expected in messages_block.group(1)
    # Messages are consumed once displayed.
    assert expected not in author_client.get("/").content.decode()


@pytest.mark.parametrize("next_url", ["https://evil.example/", "//evil.example/", ""])
def test_preview_ignores_unsafe_or_missing_next(author_client, next_url):
    response = author_client.post(PREVIEW_URL, {"enabled": "1", "next": next_url})

    assert response["Location"] == reverse("home")


def test_reader_cannot_toggle_preview(reader_client):
    response = reader_client.post(PREVIEW_URL, {"enabled": "1"})

    assert response.status_code == 403
    assert READER_PREVIEW_SESSION_KEY not in reader_client.session


def test_anonymous_preview_redirects_to_login(client):
    response = client.post(PREVIEW_URL, {"enabled": "1"})

    assert response.status_code == 302
    assert response["Location"].startswith(f"{LOGIN_URL}?next=")


def test_preview_rejects_get(author_client):
    assert author_client.get(PREVIEW_URL).status_code == 405


def test_preview_requires_csrf_token(author_user):
    client = Client(enforce_csrf_checks=True)
    client.force_login(author_user)

    response = client.post(PREVIEW_URL, {"enabled": "1"})

    assert response.status_code == 403
    assert READER_PREVIEW_SESSION_KEY not in client.session


# --------------------------------------------------------------------------------------------
# author_required / AuthorRequiredMixin
# --------------------------------------------------------------------------------------------


@author_required
def decorated_view(request):
    return HttpResponse("ok")


class MixinView(AuthorRequiredMixin, View):
    def get(self, request):
        return HttpResponse("ok")


VIEWS = {"decorator": decorated_view, "mixin": MixinView.as_view()}


def call(view, user, *, preview=False):
    request = RequestFactory().get("/protected/?x=1")
    request.user = user
    request.session = SessionStore()
    if preview:
        request.session[READER_PREVIEW_SESSION_KEY] = True
    return view(request)


@pytest.mark.parametrize("kind", list(VIEWS))
def test_guard_redirects_anonymous_to_login(kind):
    response = call(VIEWS[kind], AnonymousUser())

    assert response.status_code == 302
    assert response["Location"] == f"{LOGIN_URL}?next=/protected/%3Fx%3D1"


@pytest.mark.parametrize("kind", list(VIEWS))
@pytest.mark.parametrize(
    "user_fields", [{"reader": True}, {"is_active": False}], ids=["reader", "inactive"]
)
def test_guard_forbids_non_authors(kind, user_fields):
    with pytest.raises(PermissionDenied):
        call(VIEWS[kind], UserFactory(**user_fields))


@pytest.mark.parametrize("kind", list(VIEWS))
@pytest.mark.parametrize("preview", [False, True], ids=["author", "author-preview"])
def test_guard_lets_authors_through(kind, preview):
    response = call(VIEWS[kind], UserFactory(), preview=preview)

    assert response.status_code == 200
