"""Tests for the ml work --id command and CONTRACT ui_only list."""

import json
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from catalog.models import Work
from ledger.management.commands.ml import CONTRACT

pytestmark = pytest.mark.black_box


class MlWorkCommandTests(TestCase):
    """Verify ml work --id delegates to work_get and returns JSON."""

    def setUp(self):
        """Create a test user and catalog work."""
        self.user = get_user_model().objects.create_user(
            username="cli_user",
            password="pw",  # noqa: S106
        )
        self.work = Work.objects.create(title="Test Movie", kind="movie")

    def test_contract_declares_work_and_ui_only(self):
        """CONTRACT lists work command and explicit ui_only entries."""
        self.assertIn("work", CONTRACT["commands"])
        self.assertTrue(CONTRACT.get("ui_only"))

    def test_work_command_returns_work_details(self):
        """Return the JSON envelope for the requested catalog work."""
        out = StringIO()
        call_command(
            "ml",
            "work",
            "--user",
            self.user.username,
            "--id",
            str(self.work.id),
            stdout=out,
        )
        payload = json.loads(out.getvalue())
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["command"], "work")
        self.assertEqual(payload["data"]["title"], "Test Movie")
