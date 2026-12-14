import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from unfold.admin import ModelAdmin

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


@pytest.fixture
def staff_author_client(client):
    client.force_login(UserFactory(username="staff-author", is_staff=True, is_superuser=True))
    return client


def test_user_admin_is_unfold_with_role():
    user_admin = admin.site._registry[get_user_model()]

    assert isinstance(user_admin, ModelAdmin)
    assert "role" in user_admin.list_display
    assert "role" in user_admin.list_filter
    assert ("Rôle", {"fields": ("role",)}) in user_admin.fieldsets
    assert any("role" in options["fields"] for _, options in user_admin.add_fieldsets)


def test_group_admin_is_unfold():
    assert isinstance(admin.site._registry[Group], ModelAdmin)


def test_user_changelist_shows_role(staff_author_client):
    UserFactory(username="someone-reading", reader=True)

    response = staff_author_client.get(reverse("admin:accounts_user_changelist"))

    html = response.content.decode()
    assert response.status_code == 200
    assert "someone-reading" in html
    assert "Lecteur" in html
    assert "rôle" in html.lower()


def test_user_changelist_filters_on_role(staff_author_client):
    UserFactory(username="someone-reading", reader=True)
    UserFactory(username="someone-writing")
    url = reverse("admin:accounts_user_changelist")

    readers = staff_author_client.get(url, {"role__exact": "READER"})
    authors = staff_author_client.get(url, {"role__exact": "AUTHOR"})

    assert list(readers.context["cl"].result_list.values_list("username", flat=True)) == [
        "someone-reading"
    ]
    assert "someone-reading" not in authors.context["cl"].result_list.values_list(
        "username", flat=True
    )
    assert "someone-writing" in authors.context["cl"].result_list.values_list("username", flat=True)


def test_user_change_page_has_role_section(staff_author_client):
    user = UserFactory(reader=True)

    response = staff_author_client.get(reverse("admin:accounts_user_change", args=[user.pk]))

    assert response.status_code == 200
    assert "Rôle" in response.content.decode()


def test_staff_author_creates_reader(staff_author_client):
    response = staff_author_client.post(
        reverse("admin:accounts_user_add"),
        {
            "username": "new-reader",
            "usable_password": "true",
            "password1": "a-Fictional-pass-42",
            "password2": "a-Fictional-pass-42",
            "role": "READER",
        },
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    created = get_user_model().objects.get(username="new-reader")
    assert created.role == get_user_model().Role.READER
    assert created.check_password("a-Fictional-pass-42")


def test_staff_reader_cannot_create_users(client):
    # Not a superuser: is_author() treats every superuser as an author.
    client.force_login(UserFactory(reader=True, is_staff=True))

    response = client.post(
        reverse("admin:accounts_user_add"),
        {
            "username": "intruder",
            "usable_password": "true",
            "password1": "a-Fictional-pass-42",
            "password2": "a-Fictional-pass-42",
            "role": "AUTHOR",
        },
    )

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("admin:login"))
    assert not get_user_model().objects.filter(username="intruder").exists()


def test_admin_login_page_renders(client):
    response = client.get(reverse("admin:login"))

    assert response.status_code == 200
    # Unfold, not the stock Django admin, renders the page.
    assert "unfold" in response.content.decode()
