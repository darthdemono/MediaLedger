"""White-box tests for InfoSerializer.get_frontend_url fallback order."""

from types import SimpleNamespace

import pytest
from django.test import SimpleTestCase

from api.serializers import InfoSerializer

pytestmark = pytest.mark.white_box


class FrontendUrlSerializerTests(SimpleTestCase):
    """Verify frontend_url prefers BASE_URL, then URLS[0], then localhost."""

    def test_prefers_base_url_over_urls(self):
        """BASE_URL wins when both BASE_URL and URLS are configured."""
        obj = SimpleNamespace(
            BASE_URL="https://base.example", URLS=["https://urls.example"]
        )
        self.assertEqual(InfoSerializer().get_frontend_url(obj), "https://base.example")

    def test_uses_first_configured_url(self):
        """URLS[0] is returned when BASE_URL is empty."""
        obj = SimpleNamespace(
            BASE_URL="", URLS=["https://ml.example", "https://alt.example"]
        )
        self.assertEqual(InfoSerializer().get_frontend_url(obj), "https://ml.example")

    def test_falls_back_to_localhost(self):
        """Localhost is used only when both BASE_URL and URLS are empty."""
        obj = SimpleNamespace(BASE_URL="", URLS=[])
        self.assertEqual(
            InfoSerializer().get_frontend_url(obj), "http://localhost:8000"
        )
