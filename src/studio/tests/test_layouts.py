"""Tests for the unified Media Studio layout registry."""

import pytest
from django.test import SimpleTestCase

from studio import layouts

pytestmark = pytest.mark.white_box


class StudioLayoutsTests(SimpleTestCase):
    """Verify music, list, and milestone layouts render valid PNG bytes."""

    def test_registry_contains_core_layouts(self):
        """All core card layouts are registered."""
        for name in ("comment", "music", "list", "milestone"):
            self.assertIn(name, layouts.LAYOUTS)

    def test_music_list_and_milestone_render_png(self):
        """Music, list, and milestone helpers produce non-empty PNG output."""
        outputs = (
            layouts.render_music(
                "Track Name",
                "Favorite chorus line",
                meta=("Artist", "Album"),
                params={"theme": "black", "ratio": "square"},
            ),
            layouts.render_list(
                "Top 3 Films",
                ["Film A", "Film B", "Film C"],
                params={"theme": "black", "ratio": "portrait"},
            ),
            layouts.render_milestone(
                "Year Total",
                "100 Films",
                subtitle="Personal record",
                params={"theme": "black", "ratio": "landscape"},
            ),
        )
        for blob in outputs:
            self.assertTrue(blob.startswith(b"\x89PNG"))
