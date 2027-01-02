"""Black-box tests for the /studio/render HTTP endpoint."""

import json
from unittest.mock import patch

import pytest
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from users.models import User

pytestmark = pytest.mark.black_box


class StudioRenderApiTests(TestCase):
    """Verify GET lists layouts and POST validates input and returns PNG bytes."""

    def setUp(self):
        """Log in a test user for studio endpoint requests."""
        self.user = User.objects.create_user(
            username="studiouser",
            email="studiouser@example.com",
        )
        self.client.force_login(self.user)

    def test_get_lists_layouts(self):
        """GET /studio/render returns registered layout names."""
        res = self.client.get(reverse("studio_render"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.json()["layouts"], ["comment", "list", "milestone", "music"]
        )

    def test_post_invalid_json_returns_400(self):
        """Malformed JSON body returns HTTP 400."""
        res = self.client.post(
            reverse("studio_render"),
            data=b"{bad",
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    def test_post_unknown_layout_returns_400(self):
        """Unknown layout name returns HTTP 400."""
        res = self.client.post(
            reverse("studio_render"),
            data=json.dumps({"layout": "missing"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    def test_post_valid_layout_returns_png(self):
        """Valid JSON payload renders a PNG response."""
        fake_img = Image.new("RGB", (64, 64), (10, 20, 30))
        with patch("studio.layouts.render_layout", return_value=fake_img):
            res = self.client.post(
                reverse("studio_render"),
                data=json.dumps(
                    {"layout": "milestone", "title": "2026", "value": "42 films"}
                ),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "image/png")
        self.assertEqual(res.content[:8], b"\x89PNG\r\n\x1a\n")
