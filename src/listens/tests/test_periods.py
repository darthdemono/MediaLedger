"""Named listening periods."""

import pytest
from django.test import SimpleTestCase
from django.utils import timezone

from listens.stats import since_period

pytestmark = pytest.mark.white_box


class PeriodTests(SimpleTestCase):
    """The start of each named period."""

    def test_this_year_starts_on_new_years_day(self):
        """Year to date begins at local midnight on 1 January."""
        start = since_period("ytd")
        self.assertEqual(
            (start.year, start.month, start.day, start.hour),
            (timezone.localtime().year, 1, 1, 0),
        )
