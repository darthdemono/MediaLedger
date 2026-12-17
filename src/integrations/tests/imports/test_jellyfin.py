"""Tests for the Jellyfin watch-history importer."""

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from integrations.imports import jellyfin
from integrations.imports.helpers import MediaImportError


class JellyfinImportTests(TestCase):
    """The importer needs a configured server and a tied account."""

    def setUp(self):
        """Create a user."""
        self.user = get_user_model().objects.create_user(username="joy", password="x")  # noqa: S106

    @override_settings(ML_JELLYFIN_USERS="Joy J:joy")
    def test_account_name_comes_from_the_user_map(self):
        """The Jellyfin account is read from ML_JELLYFIN_USERS."""
        self.assertEqual(jellyfin.jellyfin_name(self.user), "Joy J")

    @override_settings(ML_JELLYFIN_USERS="")
    def test_untied_user_has_no_account(self):
        """Without a mapping there is no account."""
        self.assertEqual(jellyfin.jellyfin_name(self.user), "")

    @override_settings(JELLYFIN_URL="", JELLYFIN_NOW_KEY="")
    def test_unconfigured_server_is_an_error(self):
        """No server means a clear import error, not a crash."""
        with self.assertRaises(MediaImportError):
            jellyfin.importer("", self.user, "new")
