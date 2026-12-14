import pytest
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.backends.db import SessionStore
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory

from accounts.services.visibility import (
    READER_PREVIEW_SESSION_KEY,
    ViewMode,
    can_access_admin,
    get_view_mode,
    is_author,
    is_reader_view,
    set_reader_preview,
)
from accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def make_request(user=None, *, preview: bool = False):
    request = RequestFactory().get("/")
    request.user = user if user is not None else AnonymousUser()
    request.session = SessionStore()
    if preview:
        request.session[READER_PREVIEW_SESSION_KEY] = True
    return request


USER_CASES = {
    "anonymous": (lambda: None, False),
    "reader": (lambda: UserFactory(reader=True), False),
    "reader-forced-preview": (lambda: UserFactory(reader=True), True),
    "author": (lambda: UserFactory(), False),
    "author-preview": (lambda: UserFactory(), True),
    "superuser-reader-role": (lambda: UserFactory(reader=True, is_superuser=True), False),
    "inactive-author": (lambda: UserFactory(is_active=False), False),
}

EXPECTED = {
    "anonymous": (ViewMode.READER, True),
    "reader": (ViewMode.READER, True),
    "reader-forced-preview": (ViewMode.READER, True),
    "author": (ViewMode.AUTHOR, False),
    "author-preview": (ViewMode.READER_PREVIEW, True),
    "superuser-reader-role": (ViewMode.AUTHOR, False),
    "inactive-author": (ViewMode.READER, True),
}


@pytest.mark.parametrize("case", list(USER_CASES))
def test_view_mode_matrix(case):
    build_user, preview = USER_CASES[case]
    request = make_request(build_user(), preview=preview)

    assert (get_view_mode(request), is_reader_view(request)) == EXPECTED[case]


def test_view_mode_labels_are_french():
    assert dict(ViewMode.choices) == {
        "AUTHOR": "Auteur",
        "READER": "Lecteur",
        "READER_PREVIEW": "Aperçu Lecteur",
    }


def test_request_without_session_is_handled():
    request = RequestFactory().get("/")
    request.user = UserFactory()

    assert get_view_mode(request) == ViewMode.AUTHOR


@pytest.mark.parametrize(
    ("user_fields", "expected"),
    [
        ({}, True),
        ({"reader": True}, False),
        ({"reader": True, "is_superuser": True}, True),
        ({"is_active": False}, False),
    ],
)
def test_is_author(user_fields, expected):
    assert is_author(UserFactory(**user_fields)) is expected


def test_is_author_rejects_anonymous_and_none():
    assert is_author(AnonymousUser()) is False
    assert is_author(None) is False


def test_set_reader_preview_toggles_for_author():
    request = make_request(UserFactory())

    set_reader_preview(request, True)
    assert get_view_mode(request) == ViewMode.READER_PREVIEW

    set_reader_preview(request, False)
    assert get_view_mode(request) == ViewMode.AUTHOR
    assert READER_PREVIEW_SESSION_KEY not in request.session


@pytest.mark.parametrize("build_user", [lambda: None, lambda: UserFactory(reader=True)])
def test_set_reader_preview_is_author_only(build_user):
    request = make_request(build_user())

    with pytest.raises(PermissionDenied):
        set_reader_preview(request, True)
    assert READER_PREVIEW_SESSION_KEY not in request.session


@pytest.mark.parametrize(
    ("user_fields", "expected"),
    [
        ({"is_staff": True}, True),
        ({"is_staff": False}, False),
        ({"is_staff": True, "reader": True}, False),
        ({"is_staff": True, "is_active": False}, False),
        ({"is_staff": True, "reader": True, "is_superuser": True}, True),
    ],
)
def test_can_access_admin(user_fields, expected):
    assert can_access_admin(UserFactory(**user_fields)) is expected


def test_can_access_admin_rejects_anonymous():
    assert can_access_admin(AnonymousUser()) is False
