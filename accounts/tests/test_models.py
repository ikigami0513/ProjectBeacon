import pytest
from django.contrib.auth import get_user_model

from accounts.models import User
from accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_auth_user_model_is_accounts_user():
    assert get_user_model() is User


def test_role_defaults_to_author():
    user = User.objects.create_user(username="plain")

    assert user.role == User.Role.AUTHOR


def test_superuser_defaults_to_author():
    user = User.objects.create_superuser(username="admin", password="x")

    assert user.role == User.Role.AUTHOR


def test_reader_trait_sets_reader_role():
    assert UserFactory(reader=True).role == User.Role.READER


def test_str_prefers_first_name():
    assert str(UserFactory.build(username="jdoe", first_name="Jane")) == "Jane"


def test_str_falls_back_to_username():
    assert str(UserFactory.build(username="jdoe", first_name="")) == "jdoe"


def test_role_field_definition():
    field = User._meta.get_field("role")

    assert field.max_length == 15
    assert field.verbose_name == "rôle"


def test_role_labels_are_french():
    assert dict(User.Role.choices) == {"AUTHOR": "Auteur", "READER": "Lecteur"}


def test_model_verbose_names_are_french():
    assert User._meta.verbose_name == "utilisateur"
    assert User._meta.verbose_name_plural == "utilisateurs"
