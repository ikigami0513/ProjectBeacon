import pytest
from django.contrib import admin
from django.urls import reverse

from accounts.admin_site import BeaconAdminSite
from accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_admin_redirects_anonymous_to_login(client):
    response = client.get(reverse("admin:index"))

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("admin:login"))


def test_admin_uses_beacon_site():
    assert isinstance(admin.site, BeaconAdminSite)


def test_staff_reader_is_refused(client):
    client.force_login(UserFactory(reader=True, is_staff=True))

    response = client.get(reverse("admin:index"))

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("admin:login"))


def test_non_staff_author_is_refused(client):
    client.force_login(UserFactory(is_staff=False))

    response = client.get(reverse("admin:index"))

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("admin:login"))


def test_staff_author_has_access(client):
    client.force_login(UserFactory(is_staff=True))

    assert client.get(reverse("admin:index")).status_code == 200


def test_admin_login_page_renders(client):
    response = client.get(reverse("admin:login"))

    assert response.status_code == 200
    # Unfold, not the stock Django admin, renders the page.
    assert "unfold" in response.content.decode()
