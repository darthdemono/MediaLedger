"""Tests for continuing airing episode numbering on TMDB anime mappings."""

import pytest
from django.test import SimpleTestCase

from integrations.webhooks.anime_mappings import get_mal_id_from_tmdb_show

pytestmark = pytest.mark.white_box


class AnimeMappingContinueTests(SimpleTestCase):
    """Verify TMDB show mappings continue past listed range for airing episodes."""

    def test_tmdb_show_continues_single_target_past_range(self):
        """Episode 12 continues a single 1-11 MAL mapping."""
        data = {"tmdb_show:99:s2": {"mal:54321": {"1-11": "1-11"}}}
        self.assertEqual(get_mal_id_from_tmdb_show(data, 99, 2, 12), (54321, 12))

    def test_tmdb_show_stops_beyond_ahead_window(self):
        """Episodes far past the mapped range return (None, None)."""
        data = {"tmdb_show:99:s2": {"mal:54321": {"1-11": "1-11"}}}
        self.assertEqual(get_mal_id_from_tmdb_show(data, 99, 2, 20), (None, None))
