import pytest

from accounts.models import User

pytestmark = pytest.mark.django_db


def test_author_and_reader_fixtures_have_expected_roles(author_user, reader_user):
    assert author_user.role == User.Role.AUTHOR
    assert reader_user.role == User.Role.READER


def test_author_client_is_logged_in(author_client, author_user):
    assert int(author_client.session["_auth_user_id"]) == author_user.pk


def test_reader_client_is_logged_in(reader_client, reader_user):
    assert int(reader_client.session["_auth_user_id"]) == reader_user.pk


def test_media_root_is_isolated(settings, tmp_path):
    media_root = settings.MEDIA_ROOT

    assert media_root == tmp_path / "media"
