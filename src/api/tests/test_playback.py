"""Plugin playback API (/api/v1/playback/) and video scope enforcement."""

import pytest
from django.test import TestCase

from apikeys.models import ApiKey
from listens import live
from users.models import User

pytestmark = pytest.mark.black_box


class PlaybackApiTests(TestCase):
    """Push, list, clear, and enforce video playback scopes."""

    def setUp(self):
        """Create a user with video, music, and game API keys."""
        self.user = User.objects.create_user(username="vp", password="x")  # noqa: S106
        _, self.video_key = ApiKey.issue(
            self.user, "mpv", ["videos:submit", "videos:read"]
        )
        _, self.music_key = ApiKey.issue(
            self.user, "lumae", ["listens:submit", "listens:read"]
        )
        _, self.game_key = ApiKey.issue(
            self.user, "watcher", ["games:submit", "games:read"]
        )

    def _auth(self, key):
        return {"HTTP_AUTHORIZATION": f"Token {key}"}

    def test_push_list_and_clear_video_playback(self):
        """A pushed movie appears in /api/v1/playback/ and live.items(), then clears."""
        resp = self.client.post(
            "/api/v1/playback/",
            {
                "kind": "movie",
                "title": "Spirited Away",
                "source": "mpv",
                "position": 120,
                "duration": 7500,
                "image": "https://example.com/poster.jpg",
            },
            content_type="application/json",
            **self._auth(self.video_key),
        )
        self.assertEqual(resp.status_code, 200)

        listed = self.client.get("/api/v1/playback/", **self._auth(self.video_key))
        self.assertEqual(listed.status_code, 200)
        results = listed.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["kind"], "movie")
        self.assertEqual(results[0]["title"], "Spirited Away")
        self.assertEqual(results[0]["source"], "mpv")
        self.assertEqual(results[0]["total"], 7500)

        live_rows = live.items(self.user)
        self.assertTrue(
            any(
                r["kind"] == "movie" and r["title"] == "Spirited Away"
                for r in live_rows
            )
        )

        stop = self.client.post(
            "/api/v1/playback/",
            {"source": "mpv", "stopped": True},
            content_type="application/json",
            **self._auth(self.video_key),
        )
        self.assertEqual(stop.status_code, 200)
        after = self.client.get("/api/v1/playback/", **self._auth(self.video_key))
        self.assertEqual(after.json()["results"], [])

    def test_video_endpoint_rejects_wrong_scopes(self):
        """Music and game keys cannot read or push video playback."""
        for key in (self.music_key, self.game_key):
            with self.subTest(key=key[:12]):
                post = self.client.post(
                    "/api/v1/playback/",
                    {"kind": "episode", "title": "Severance"},
                    content_type="application/json",
                    **self._auth(key),
                )
                self.assertEqual(post.status_code, 403)
                get = self.client.get("/api/v1/playback/", **self._auth(key))
                self.assertEqual(get.status_code, 403)

    def test_invalid_kind_and_missing_title_return_400(self):
        """Bad kind or missing title is rejected cleanly."""
        bad_kind = self.client.post(
            "/api/v1/playback/",
            {"kind": "podcast", "title": "Show"},
            content_type="application/json",
            **self._auth(self.video_key),
        )
        self.assertEqual(bad_kind.status_code, 400)

        missing_title = self.client.post(
            "/api/v1/playback/",
            {"kind": "anime"},
            content_type="application/json",
            **self._auth(self.video_key),
        )
        self.assertEqual(missing_title.status_code, 400)
