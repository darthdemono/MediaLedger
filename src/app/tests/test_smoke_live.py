"""The smoke check reads through the running server, and manage.py drops root."""

import io
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase

import manage

pytestmark = pytest.mark.black_box


class SmokeThroughServer(TestCase):
    """What the server answers is what counts."""

    def setUp(self):
        """Make the user the check reads as."""
        get_user_model().objects.create_user("u", password="p")  # noqa: S106

    def run_smoke(self, status, location=""):
        """Run smoke against a server that always answers the same."""
        reply = mock.Mock(status_code=status, headers={"Location": location})
        out = io.StringIO()
        with (
            mock.patch("requests.get"),
            mock.patch("requests.Session.get", return_value=reply) as get,
        ):
            call_command("smoke", "u", url="http://server", stdout=out)
        self.assertTrue(get.call_args.args[0].startswith("http://server/"))
        return out.getvalue()

    def test_a_working_server_passes(self):
        """All 200 means no failures."""
        self.assertIn(" 0 failed", self.run_smoke(200))

    def test_a_server_error_fails(self):
        """A 500 from the server is reported."""
        with self.assertRaises(CommandError):
            self.run_smoke(500)

    def test_being_sent_to_login_fails(self):
        """A check that is not signed in has checked nothing."""
        with self.assertRaises(CommandError):
            self.run_smoke(302, "/accounts/login/?next=/")


class DropRoot(TestCase):
    """docker exec starts as root."""

    def test_root_becomes_the_web_user(self):
        """Only once the database folder belongs to that user."""
        for owner, expected in ((1000, 1), (0, 0)):
            with (
                mock.patch("os.getuid", return_value=0),
                mock.patch("pathlib.Path.stat", return_value=mock.Mock(st_uid=owner)),
                mock.patch("os.setgroups"),
                mock.patch("os.setgid"),
                mock.patch("os.setuid") as setuid,
            ):
                manage.run_as_web_user()
            self.assertEqual(setuid.call_count, expected, owner)
