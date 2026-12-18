"""Top tracks, albums and artists: counts, period, clamp and isolation."""

from webapi.tests.support import BASE, WebApiCase, add_listen


class TopTests(WebApiCase):
    """Top lists are grouped in the database and paged."""

    def setUp(self):
        """Give Ana a repeated track so the ranking has a clear leader."""
        super().setUp()
        for _ in range(3):
            add_listen(self.ana, artist="Ana Artist", track="Ana Song", hours_ago=5)

    def test_top_tracks_counts(self):
        """The most played track comes first with its listen count."""
        body = self.client.get(BASE + "top/tracks", **self.read).json()
        self.assertEqual(body["items"][0]["title"], "Ana Song")
        self.assertEqual(body["items"][0]["listen_count"], 4)

    def test_top_albums_counts(self):
        """Albums group listens by release name."""
        body = self.client.get(BASE + "top/albums", **self.read).json()
        self.assertEqual(body["items"][0]["title"], "Album A")
        self.assertEqual(body["items"][0]["listen_count"], 4)

    def test_top_artists_counts_and_isolation(self):
        """Artists count only Ana's listens."""
        body = self.client.get(BASE + "top/artists", **self.read).json()
        names = [item["name"] for item in body["items"]]
        self.assertEqual(names, ["Ana Artist"])
        self.assertEqual(body["items"][0]["listen_count"], 4)

    def test_limit_clamped_to_100(self):
        """A huge limit is reported back as 100."""
        body = self.client.get(BASE + "top/tracks?limit=9999", **self.read).json()
        self.assertEqual(body["limit"], 100)

    def test_unknown_period_is_400(self):
        """An unknown period is rejected."""
        response = self.client.get(BASE + "top/artists?period=decade", **self.read)
        self.assertEqual(response.status_code, 400)

    def test_period_week_keeps_recent_listens(self):
        """Recent listens still count inside the week window."""
        body = self.client.get(BASE + "top/artists?period=week", **self.read).json()
        self.assertEqual(body["items"][0]["listen_count"], 4)
