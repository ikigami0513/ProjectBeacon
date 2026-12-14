"""SQLite must run in WAL mode with foreign keys enforced."""

import pytest
from django.conf import settings
from django.db import connection
from django.db.backends.sqlite3.base import DatabaseWrapper


def _pragma(conn, name: str):
    with conn.cursor() as cursor:
        cursor.execute(f"PRAGMA {name}")
        return cursor.fetchone()[0]


@pytest.fixture
def file_connection(tmp_path, django_db_blocker):
    """A fresh connection to an on-disk database built from the project settings.

    The pytest database is in memory, where WAL is impossible; a file proves what
    ``migrate`` produces for ``db.sqlite3``.
    """
    settings_dict = {
        **connection.settings_dict,
        "NAME": tmp_path / "wal-check.sqlite3",
        "OPTIONS": dict(settings.DATABASES["default"]["OPTIONS"]),
    }
    wrapper = DatabaseWrapper(settings_dict, alias="wal_check")
    with django_db_blocker.unblock():
        yield wrapper
        wrapper.close()


def test_file_database_uses_wal(file_connection):
    assert _pragma(file_connection, "journal_mode") == "wal"


def test_file_database_enforces_foreign_keys(file_connection):
    assert _pragma(file_connection, "foreign_keys") == 1


def test_file_database_uses_normal_synchronous(file_connection):
    # 1 == NORMAL, the recommended level with WAL.
    assert _pragma(file_connection, "synchronous") == 1


@pytest.mark.django_db
def test_default_connection_enforces_foreign_keys():
    assert _pragma(connection, "foreign_keys") == 1


def test_transactions_are_immediate():
    assert settings.DATABASES["default"]["OPTIONS"]["transaction_mode"] == "IMMEDIATE"
