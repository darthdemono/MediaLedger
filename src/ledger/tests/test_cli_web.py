"""ml web reaches the same pages and buttons the browser does."""

import json
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase

pytestmark = pytest.mark.black_box


class Web(TestCase):
    """Read and write through the whole app from the command line."""

    def setUp(self):
        """Make the user the commands act for."""
        self.user = get_user_model().objects.create_user("u", password="x" * 12)

    def run_ml(self, *args):
        """Run one command and return its data."""
        out = StringIO()
        call_command("ml", *args, stdout=out)
        return json.loads(out.getvalue())["data"]

    def test_routes_and_a_page(self):
        """Every named route is listed and a page answers as the user."""
        self.assertIn(["home", "/"], self.run_ml("routes", "home"))
        self.assertEqual(self.run_ml("web", "home", "--user", "u")["status"], 200)

    def test_a_form_post_is_saved(self):
        """A button pressed from the shell changes the same setting."""
        self.run_ml("web", "nav_settings", "--user", "u", "--data", "preset=screen")
        self.user.refresh_from_db()
        self.assertFalse(self.user.game_enabled)

    def test_an_unknown_route_is_not_found(self):
        """A wrong name fails with the not found code."""
        with self.assertRaises(CommandError) as raised:
            self.run_ml("web", "no_such_page", "--user", "u")
        self.assertEqual(raised.exception.returncode, 3)
