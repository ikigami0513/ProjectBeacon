import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_admin_redirects_anonymous_to_login(client):
    response = client.get(reverse("admin:index"))

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("admin:login"))


def test_admin_login_page_renders(client):
    response = client.get(reverse("admin:login"))

    assert response.status_code == 200
    # Unfold, not the stock Django admin, renders the page.
    assert "unfold" in response.content.decode()
