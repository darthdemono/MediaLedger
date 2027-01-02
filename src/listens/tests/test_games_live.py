"""The open game source endpoint and Playing now."""

import json

import pytest
from django.test import TestCase
from django.urls import reverse

from apikeys.models import ApiKey
from listens import live
from users.models import User

pytestmark = pytest.mark.black_box


class GameSourceTests(TestCase):
    """A pushed game shows in Playing now and can be cleared."""

    def setUp(self):
        """Create a user with game, music, and legacy tokens."""
        self.user = User.objects.create_user(username="joy", password="x")  # noqa: S106
        self.user.token = "tok123"  # noqa: S105
        self.user.save()
        _, self.game_key = ApiKey.issue(
            self.user, "PC game watcher", ["games:submit", "games:read"]
        )
        _, self.music_key = ApiKey.issue(
            self.user, "Music", ["listens:submit", "listens:read"]
        )

    def push(self, body, token=None):
        """POST a game update."""
        auth = token if token is not None else self.game_key
        return self.client.post(
            reverse("ml_games_playing"),
            json.dumps(body),
            content_type="application/json",
            headers={"Authorization": f"Token {auth}"},
        )

    def test_game_appears_and_clears(self):
        """A pushed game is listed, then removed when stopped."""
        self.assertEqual(
            self.push({"title": "Warframe", "source": "pc"}).status_code, 200
        )
        shown = live.items(self.user)
        self.assertEqual([i["title"] for i in shown], ["Warframe"])
        self.assertEqual(shown[0]["kind"], "game")
        self.push({"stopped": True, "source": "pc"})
        self.assertEqual(live.items(self.user), [])

    def test_bad_token_and_body(self):
        """No token is 401, no title is 400."""
        bad = self.push({"title": "x"}, token="nope")  # noqa: S106
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(self.push({"nothing": 1}).status_code, 400)

    def test_game_endpoints_reject_music_only_key(self):
        """Music listens scopes must not access game watcher endpoints."""
        play_resp = self.push({"title": "Warframe", "source": "pc"}, self.music_key)
        self.assertEqual(play_resp.status_code, 403)
        self.assertEqual(play_resp.json()["scope"], "games:submit")

        titles_denied = self.client.get(
            reverse("ml_games_titles"),
            headers={"Authorization": f"Token {self.music_key}"},
        )
        self.assertEqual(titles_denied.status_code, 403)
        self.assertEqual(titles_denied.json()["scope"], "games:read")

        titles_ok = self.client.get(
            reverse("ml_games_titles"),
            headers={"Authorization": f"Token {self.game_key}"},
        )
        self.assertEqual(titles_ok.status_code, 200)
