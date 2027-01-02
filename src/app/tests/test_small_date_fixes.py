"""Dates that used to be lost, faked or refused."""

from datetime import datetime, timedelta

import pytest
from django.test import SimpleTestCase
from django.utils import timezone

from app.statistics import calculate_streaks
from events.models import SentinelDatetime
from integrations.imports.hltb import HowLongToBeatImporter

pytestmark = pytest.mark.white_box


class DateFixTests(SimpleTestCase):
    """Partial import dates, placeholder times and running streaks."""

    def test_unknown_month_and_day_become_the_first(self):
        """HowLongToBeat writes 00 for what was not recorded."""
        parse = HowLongToBeatImporter._parse_hltb_date
        parsed = parse(None, "2024-00-00")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (2024, 1, 1))
        self.assertIsNone(parse(None, "0000-00-00"))

    def test_placeholder_time_is_recognised(self):
        """A release with only a date carries the sentinel time."""
        value = datetime(  # noqa: DTZ001
            2026,
            1,
            1,
            SentinelDatetime.HOUR,
            SentinelDatetime.MINUTE,
            SentinelDatetime.SECOND,
            SentinelDatetime.MICROSECOND,
        )
        self.assertTrue(SentinelDatetime.is_sentinel_time(value))
        self.assertFalse(SentinelDatetime.is_sentinel_time(value.replace(second=0)))

    def test_streak_still_runs_before_anything_happens_today(self):
        """Yesterday's activity keeps the current streak."""
        today = timezone.localdate()
        days = {today - timedelta(days=n): 1 for n in (1, 2, 3)}
        self.assertEqual(calculate_streaks(days, today), (3, 3))
