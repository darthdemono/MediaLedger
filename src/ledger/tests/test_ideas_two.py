"""Franchise completion, this week, radar alerts and the other second-round ideas."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app import upnext
from catalog.models import CreatorFollow, Credit, Kind, Work
from events import alerts
from ledger import insight
from ledger.models import Experience, Opinion, Progress
from ownership.models import Entitlement
from relations import map as tree_map
from relations.models import Franchise, FranchiseMembership, Relation
from sports import services as sports
from sports.models import Follow

pytestmark = pytest.mark.black_box


class SecondIdeaTests(TestCase):
    """What is done, what is coming and where a song is from."""

    def setUp(self):
        """Log a user in."""
        cache.clear()
        self.user = get_user_model().objects.create_user("x", password="x")  # noqa: S106
        self.client.force_login(self.user)

    def _work(self, title, date="2000-01-01", kind=Kind.MOVIE):
        return Work.objects.create(kind=kind, title=title, first_release_date=date)

    def _saga(self):
        node = Franchise.objects.create(name="Saga")
        works = [
            self._work("One"),
            self._work("Two"),
            self._work("Later", "2999-01-01"),
            self._work("Score", kind=Kind.ALBUM),
        ]
        for work in works:
            FranchiseMembership.objects.create(franchise=node, work=work)
        return node, works

    def test_completion_counts_released_entries(self):
        """Unreleased entries and soundtracks do not stop a set being complete."""
        node, (one, two, _, _) = self._saga()
        Progress.objects.create(user=self.user, work=one, status="Completed")
        self.assertEqual(
            tree_map.completion(self.user, one),
            {"franchise": node, "done": 1, "total": 2},
        )
        self.assertContains(
            self.client.get(reverse("ml_work", args=[one.pk])), "1 of 2 done"
        )
        now = timezone.now()
        Progress.objects.create(user=self.user, work=two, status="Completed")
        Experience.objects.create(user=self.user, work=two, ended_at=now)
        start, end = now - timedelta(days=1), now + timedelta(days=1)
        # an undated finish leaves the completion day unknown
        self.assertEqual(tree_map.finished_between(self.user, start, end), [])
        Experience.objects.create(user=self.user, work=one, ended_at=now)
        self.assertEqual(tree_map.finished_between(self.user, start, end), [node])
        self.assertEqual(insight.rewind(self.user, now.year)["franchises"], ["Saga"])
        page = self.client.get(reverse("ml_franchise", args=[node.pk]))
        self.assertContains(page, "2 of 2 done")
        self.assertContains(page, "complete")

    def test_this_week_and_calendar(self):
        """A followed match and a leaving title show on Home and in the file."""
        sports.add_event(
            title="Derby",
            type="match",
            starts_at=timezone.now() + timedelta(days=2),
            participants=["Us"],
        )
        Follow.objects.create(user=self.user, kind="team", name="Us")
        work = self._work("Going")
        Entitlement.objects.create(
            user=self.user,
            work=work,
            store="netflix",
            kind="subscription",
            leaves_on=timezone.localdate() + timedelta(days=3),
        )
        titles = [r["title"] for r in upnext.also_this_week(self.user)]
        self.assertEqual(titles, ["Derby", "Going leaves netflix"])
        ics = self.client.get(reverse("export_calendar")).content.decode()
        self.assertIn("Derby", ics)
        self.assertIn("Going leaves netflix", ics)

    def test_radar_alert_once(self):
        """Only what is still coming is announced, and only one time."""
        self.user.notification_urls = "json://localhost/x"
        self.user.release_notifications_enabled = True
        self.user.save()
        CreatorFollow.objects.create(user=self.user, name="Dee", key="dee")
        rows = [
            {"by": "Dee", "title": "Next", "date": "2999-01-01", "coming": True},
            {"by": "Dee", "title": "Old", "date": "2000-01-01", "coming": False},
        ]
        with (
            patch("events.alerts.radar.releases", return_value=(rows, [])),
            patch("events.alerts.send_user_notification") as sent,
        ):
            self.assertEqual(alerts.radar_alerts(), 1)
            self.assertIsNone(alerts.radar_alerts())
        self.assertIn("Next", sent.call_args.args[3])
        self.assertNotIn("Old", sent.call_args.args[3])

    def test_creator_suggestions(self):
        """Three highly rated works by one person suggest a follow."""
        for title in ("A", "B", "C"):
            work = self._work(title)
            Credit.objects.create(work=work, name="Dee", key="dee", role="director")
            Opinion.objects.create(user=self.user, work=work, rating=4.5)
        self.assertContains(self.client.get(reverse("ml_creators")), "3 of their works")

    def test_soundtrack_source(self):
        """A linked album names what it is the soundtrack of."""
        from relations.views import soundtrack_of  # noqa: PLC0415

        game = self._work("Night City", kind=Kind.GAME)
        album = self._work("Score", kind=Kind.ALBUM)
        Relation.objects.create(
            from_work=game, to_work=album, type=Relation.Type.SOUNDTRACK
        )
        Opinion.objects.create(user=self.user, work=game, rating=4.5)
        self.assertEqual(
            [r["work"] for r in soundtrack_of(self.user, album.pk)], [game]
        )
        self.assertEqual(soundtrack_of(self.user, None), [])
