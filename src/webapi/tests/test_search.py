"""Search: q required, ten results per kind, isolation between users."""

from webapi.tests.support import BASE, WebApiCase, add_listen, bearer


class SearchTests(WebApiCase):
    """Search reads only the caller's library."""

    def setUp(self):
        """Use a key with library:read, which search needs."""
        super().setUp()
        self.read = bearer(self.ana, ["library:read"])

    def test_empty_q_is_400(self):
        """A blank q is a 400."""
        response = self.client.get(BASE + "search?q=%20", **self.read)
        self.assertEqual(response.status_code, 400)

    def test_finds_own_artist_and_track(self):
        """A query finds Ana's artist and track."""
        body = self.client.get(BASE + "search?q=Ana", **self.read).json()
        self.assertEqual([a["name"] for a in body["artists"]], ["Ana Artist"])
        self.assertEqual([t["title"] for t in body["tracks"]], ["Ana Song"])
        self.assertIn("albums", body)

    def test_isolation_ben_never_found(self):
        """Ben's artist does not appear in Ana's results."""
        body = self.client.get(BASE + "search?q=Ben", **self.read).json()
        self.assertEqual(body["artists"], [])
        self.assertEqual(body["tracks"], [])

    def test_ten_results_per_kind_cap(self):
        """Each kind returns at most ten rows."""
        for n in range(12):
            add_listen(self.ana, artist=f"Ana Band {n}", track=f"Ana Tune {n}")
        body = self.client.get(BASE + "search?q=Ana%20Band", **self.read).json()
        self.assertEqual(len(body["artists"]), 10)
