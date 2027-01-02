"""A show with no tracked season still renders in every home section."""

from unittest import mock

import pytest
from django.template.loader import render_to_string
from django.test import TestCase

from app.models import MediaTypes, Status

pytestmark = pytest.mark.white_box


class HomeTvCardTests(TestCase):
    """Shows have no progress unit, so their card has no progress buttons."""

    def test_a_paused_show_card_has_no_progress_buttons(self):
        """Rendering used to fail with a missing unit for shows."""
        media = mock.Mock()
        media.item.media_type = MediaTypes.TV.value
        media.item.media_id = "1"
        media.item.source = "tmdb"
        media.item.title = "Show"
        media.item.season_number = None
        media.item.episode_number = None
        media.id = 1
        html = render_to_string(
            "app/components/home_grid.html",
            {
                "media_list": {"items": [media], "total": 1},
                "media_type": MediaTypes.TV.value,
                "home_status": Status.PAUSED.value,
                "Status": Status,
                "MediaTypes": MediaTypes,
                "user": mock.Mock(progress_bar=True),
            },
        )
        self.assertNotIn("One more", html)
