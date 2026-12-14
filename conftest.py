"""Project-wide pytest fixtures. May import factories from every app."""

import pytest

from accounts.tests.factories import UserFactory


@pytest.fixture(autouse=True)
def _isolated_media_root(settings, tmp_path):
    """Keep uploaded files out of the repository's media/ directory."""
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def author_user(db):
    return UserFactory(username="author")


@pytest.fixture
def reader_user(db):
    return UserFactory(username="reader", reader=True)


@pytest.fixture
def author_client(client, author_user):
    client.force_login(author_user)
    return client


@pytest.fixture
def reader_client(client, reader_user):
    client.force_login(reader_user)
    return client
