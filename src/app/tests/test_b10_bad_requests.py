"""Black-box tests ensuring missing POST fields return 400, not 500."""

import pytest
from django.test import TestCase
from django.urls import reverse

from users.models import User

pytestmark = pytest.mark.black_box


class MissingPostFieldTests(TestCase):
    """Verify media_save, media_delete, and episode_save reject incomplete POSTs."""

    def setUp(self):
        """Log in a test user for POST requests."""
        self.user = User.objects.create_user(
            username="b10user",
            email="b10user@example.com",
        )
        self.client.force_login(self.user)

    def test_media_save_missing_fields_returns_400(self):
        """Missing media_id, source, or media_type returns HTTP 400."""
        url = reverse("media_save")
        for payload in (
            {},
            {"media_id": "1", "source": "tmdb"},
            {"media_id": "1", "media_type": "movie"},
            {"source": "tmdb", "media_type": "movie"},
        ):
            response = self.client.post(url, payload)
            self.assertEqual(response.status_code, 400, payload)

    def test_media_delete_missing_fields_returns_400(self):
        """Missing instance_id or media_type returns HTTP 400."""
        url = reverse("media_delete")
        for payload in ({}, {"instance_id": "1"}, {"media_type": "movie"}):
            response = self.client.post(url, payload)
            self.assertEqual(response.status_code, 400, payload)

    def test_episode_save_missing_fields_returns_400(self):
        """Missing media_id, source, season_number, or episode_number returns 400."""
        url = reverse("episode_save")
        for payload in (
            {},
            {"media_id": "1", "source": "tmdb"},
            {"media_id": "1", "source": "tmdb", "season_number": "1"},
            {"media_id": "1", "source": "tmdb", "episode_number": "1"},
            {
                "media_id": "1",
                "source": "tmdb",
                "season_number": "abc",
                "episode_number": "1",
            },
        ):
            response = self.client.post(url, payload)
            self.assertEqual(response.status_code, 400, payload)
