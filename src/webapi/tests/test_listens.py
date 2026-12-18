"""Listen history and now-playing: paging, clamp, time filters, isolation."""

from datetime import UTC, datetime

from django.test import Client
from django.utils import timezone

from listens.models import NowPlaying
from webapi.tests.support import BASE, WebApiCase, add_listen


class ListensTests(WebApiCase):
    """GET listens and GET now-playing for one user at a time."""

    def test_listens_shape(self):
        """Items carry time and a Koito-style track."""
        body = self.client.get(BASE + "listens", **self.read).json()
        self.assertEqual(body["page"], 1)
        self.assertEqual(body["limit"], 20)
        self.assertEqual(body["total"], 1)
        item = body["items"][0]
        self.assertEqual(item["track"]["title"], "Ana Song")
        self.assertEqual(item["track"]["artists"], [{"name": "Ana Artist"}])
        self.assertIn("time", item)

    def test_limit_is_clamped_to_100(self):
        """A limit above 100 is reported as 100."""
        body = self.client.get(BASE + "listens?limit=500", **self.read).json()
        self.assertEqual(body["limit"], 100)

    def test_page_below_one_becomes_one(self):
        """Page 0 or a junk page is served as page 1."""
        body = self.client.get(BASE + "listens?page=0", **self.read).json()
        self.assertEqual(body["page"], 1)

    def test_paging_slices_results(self):
        """Page 2 of limit 2 skips the first two listens."""
        for n in range(3):
            add_listen(self.ana, track=f"Extra {n}", hours_ago=n + 2)
        body = self.client.get(BASE + "listens?limit=2&page=2", **self.read).json()
        self.assertEqual(body["total"], 4)
        self.assertEqual(len(body["items"]), 2)

    def test_from_to_filters_by_unix_seconds(self):
        """A from bound after every listen gives an empty page."""
        later = int(datetime(2100, 1, 1, tzinfo=UTC).timestamp())
        body = self.client.get(BASE + f"listens?from={later}", **self.read).json()
        self.assertEqual(body["items"], [])

    def test_bad_from_is_400(self):
        """A from that is not a number is a 400."""
        response = self.client.get(BASE + "listens?from=yesterday", **self.read)
        self.assertEqual(response.status_code, 400)

    def test_isolation_other_user_never_seen(self):
        """Ben's listens never appear in Ana's response."""
        body = self.client.get(BASE + "listens", **self.read).json()
        titles = [item["track"]["title"] for item in body["items"]]
        self.assertNotIn("Ben Song", titles)

    def test_now_playing_idle_and_active(self):
        """No playback gives currently_playing false; a live row gives the track."""
        playing = {"HTTP_AUTHORIZATION": self.read["HTTP_AUTHORIZATION"]}
        self.assertEqual(
            self.client.get(BASE + "now-playing", **playing).json(),
            {"currently_playing": False},
        )
        NowPlaying.objects.create(
            user=self.ana,
            source="test",
            artist="Ana Artist",
            track="Ana Song",
            started_at=timezone.now(),
        )
        body = self.client.get(BASE + "now-playing", **playing).json()
        self.assertTrue(body["currently_playing"])
        self.assertEqual(body["track"]["title"], "Ana Song")

    def test_now_playing_isolated_per_user(self):
        """Ben's playback is invisible to Ana's key."""
        NowPlaying.objects.create(
            user=self.ben,
            source="test",
            artist="Ben Artist",
            track="Ben Song",
            started_at=timezone.now(),
        )
        body = Client().get(BASE + "now-playing", **self.read).json()
        self.assertFalse(body["currently_playing"])
