"""Tests for the unified Media Studio renderer."""

import io
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from PIL import Image

from studio import RATIOS, render

pytestmark = pytest.mark.white_box


class StudioRenderTests(TestCase):
    """Commentary cards inherit Wrapped themes, aspect ratios, and script fonts."""

    def setUp(self):
        """Create a test user and sample media entry."""
        self.user = get_user_model().objects.create_user(username="st", password="p")  # noqa: S106
        item = SimpleNamespace(
            title="Arrival",
            image="",
            release_year=2016,
            media_type="movie",
            meta=["Movie", "Denis Villeneuve"],
        )
        self.media = SimpleNamespace(
            item=item,
            notes="Beautiful **sound** and pacing.",
            score=9,
            status="Completed",
            verbatim=False,
        )

    def test_render_comment_card_respects_ratios_and_themes(self):
        """Every aspect ratio renders a valid PNG of the exact target dimensions."""
        cover = Image.new("RGB", (200, 300), (40, 80, 120))
        for ratio, expected in RATIOS.items():
            with self.subTest(ratio=ratio):
                png = render.render_comment_card(
                    self.media,
                    self.user,
                    {"ratio": ratio, "theme": "black", "card_scale": "90"},
                    cover=cover,
                )
                self.assertGreater(len(png), 1000)
                self.assertEqual(Image.open(io.BytesIO(png)).size, expected)
