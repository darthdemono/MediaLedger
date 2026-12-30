from datetime import UTC, datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase

from app import wrapped
from app.models import Game, Item
from catalog.models import Kind, Part, Work
from ledger.models import Experience


class WrappedMediaTests(TestCase):
    """Anime split, episode-level stats, game playtime, and timelines."""

    def setUp(self):
        """Create one user with anime episodes, a movie, and a game."""
        self.user = get_user_model().objects.create_user(username="wm", password="p")  # noqa: S106
        self.now = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)
        self.anime = Work.objects.create(
            kind=Kind.SHOW, title="Frieren", facets=["anime"]
        )
        self.show = Work.objects.create(kind=Kind.SHOW, title="Severance")
        self.movie = Work.objects.create(kind=Kind.MOVIE, title="Arrival")
        game_item = Item.objects.create(
            media_id="g1",
            source="igdb",
            media_type="game",
            title="Elden Ring",
            image="http://x/g.jpg",
        )
        self.game = Work.objects.create(
            kind=Kind.GAME, title="Elden Ring", item=game_item
        )
        Game.objects.bulk_create(
            [Game(user=self.user, item=game_item, status="Completed", progress=180)]
        )
        ep1 = Part.objects.create(work=self.anime, number=1, title="Ep 1")
        ep2 = Part.objects.create(work=self.anime, number=2, title="Ep 2")
        ep3 = Part.objects.create(work=self.anime, number=3, title="Ep 3")
        tv1 = Part.objects.create(work=self.show, number=1, title="Ep 1")
        Experience.objects.create(
            user=self.user, part=ep1, ended_at=self.now - timedelta(days=1)
        )
        Experience.objects.create(user=self.user, part=ep2, ended_at=self.now)
        Experience.objects.create(user=self.user, part=ep3, ended_at=self.now)
        Experience.objects.create(user=self.user, part=tv1, ended_at=self.now)
        Experience.objects.create(
            user=self.user, work=self.movie, ended_at=self.now - timedelta(days=2)
        )
        Experience.objects.create(
            user=self.user, work=self.game, ended_at=self.now - timedelta(days=2)
        )

    def test_all_media_sections_build_and_split_anime(self):
        """All new all-media sections return accurate rows."""
        names = (
            "media_totals,anime,episodes_summary,top_shows_eps,"
            "binge_day,watch_streak,games_summary,movies_summary,"
            "media_clock,media_weekday,media_months"
        )
        report = wrapped.build(
            self.user,
            {"period": "all", "sections": names},
            UTC,
            now=self.now,
        )
        got = {s["key"]: s["rows"] for s in report["sections"]}
        self.assertEqual(len(got["anime"]), 2)
        self.assertEqual(got["anime"][0]["name"], "1 anime")
        self.assertEqual(got["anime"][0]["sub"], "3 episodes")
        self.assertEqual(got["episodes_summary"][0]["value"], "4")
        self.assertEqual(got["episodes_summary"][2]["value"], "3")
        self.assertEqual(got["episodes_summary"][3]["value"], "1")
        self.assertEqual(got["top_shows_eps"][0]["name"], "Frieren")
        self.assertEqual(got["binge_day"][0]["value"], "3 eps")
        self.assertEqual(got["watch_streak"][0]["name"], "3 days")
        self.assertEqual(got["games_summary"][1]["value"], "3.0 hrs")
        self.assertEqual(got["movies_summary"][0]["value"], "1")
        self.assertEqual(len(got["media_clock"]), 24)
        self.assertEqual(len(got["media_weekday"]), 7)
        self.assertEqual(len(got["media_months"]), 1)
