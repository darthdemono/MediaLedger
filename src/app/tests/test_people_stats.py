"""Tests for Letterboxd-style people, studio, origin, and decade statistics."""

import datetime

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase

from app import people_stats
from catalog.models import Credit, FieldClaim, Work
from ledger.models import Experience, Opinion, Progress

pytestmark = pytest.mark.white_box


class PeopleStatsTests(TestCase):
    """Verify credit, origin, decade, and all-time aggregation."""

    def setUp(self):
        """Create two works: one completed without ended_at, one dated."""
        self.user = get_user_model().objects.create_user(
            username="stats_viewer",
            password="pw",  # noqa: S106
        )
        self.w1 = Work.objects.create(
            title="Film One",
            kind="movie",
            first_release_date=datetime.date(1999, 5, 1),
        )
        self.w2 = Work.objects.create(
            title="Film Two",
            kind="movie",
            first_release_date=datetime.date(2004, 8, 15),
        )

        Progress.objects.create(
            user=self.user, work=self.w1, status=Progress.Status.COMPLETED
        )
        Experience.objects.create(
            user=self.user,
            work=self.w2,
            ended_at=datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC),
        )
        Opinion.objects.create(user=self.user, work=self.w1, rating=4.5)
        Opinion.objects.create(user=self.user, work=self.w2, rating=3.5)

        for work in (self.w1, self.w2):
            Credit.objects.create(
                work=work, name="Shared Actor", key="shared actor", role="actor"
            )
            FieldClaim.objects.create(
                work=work, field="country", value=["Japan"], source="tmdb"
            )
            FieldClaim.objects.create(
                work=work, field="languages", value=["Japanese"], source="tmdb"
            )
        Credit.objects.create(
            work=self.w1, name="Solo Director", key="solo director", role="director"
        )

    def test_all_time_includes_completed_without_ended_at(self):
        """All-time stats include Completed Progress rows missing ended_at."""
        data = people_stats.build(self.user)
        self.assertTrue(data["has_any"])
        self.assertEqual(data["total_works"], 2)

        by_role = {r["role"]: r["rows"] for r in data["roles"]}
        self.assertEqual(by_role["actor"][0]["name"], "Shared Actor")
        self.assertEqual(by_role["actor"][0]["count"], 2)
        self.assertEqual(by_role["actor"][0]["avg_score_10"], 8.0)
        self.assertEqual(by_role["director"][0]["name"], "Solo Director")
        self.assertEqual(by_role["director"][0]["count"], 1)

        self.assertEqual(data["countries"][0]["name"], "Japan")
        self.assertEqual(data["countries"][0]["count"], 2)
        self.assertEqual(data["languages"][0]["name"], "Japanese")
        self.assertEqual(data["decades"][0]["label"], "1990s")
        self.assertEqual(data["decades"][1]["label"], "2000s")

    def test_dated_range_excludes_undated_completed_progress(self):
        """Bounded date ranges only count dated Experience rows."""
        start = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
        end = datetime.datetime(2026, 12, 31, tzinfo=datetime.UTC)
        data = people_stats.build(self.user, start_date=start, end_date=end)
        self.assertEqual(data["total_works"], 1)
        by_role = {r["role"]: r["rows"] for r in data["roles"]}
        self.assertEqual(by_role["actor"][0]["count"], 1)
        self.assertNotIn("director", by_role)
