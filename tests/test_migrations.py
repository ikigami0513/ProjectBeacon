"""The pytest gate of scripts/run_queue.py must catch a forgotten migration."""

import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_no_missing_migrations():
    try:
        call_command("makemigrations", "--check", "--dry-run", verbosity=0)
    except SystemExit as exc:  # raised by --check when changes are detected
        pytest.fail(f"Missing migrations (exit code {exc.code}): run makemigrations.")
