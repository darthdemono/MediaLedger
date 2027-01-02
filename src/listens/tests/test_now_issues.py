"""Playing now, shared links, Last.fm login and the service state."""

from datetime import UTC, datetime
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from integrations.models import ProviderKey
from listens import games_live, live, lyrics, tasks
from listens.models import Listen, ListenSource

pytestmark = pytest.mark.black_box


def _item(title, artist, source):
    return {"title": title, "artist": artist, "source": source}


class NowIssueTests(TestCase):
    """One test for each reported problem."""

    def setUp(self):
        """Sign in as the owner."""
        cache.clear()
        self.user = get_user_model().objects.create_superuser(
            username="me",
            password="pw-for-tests",  # noqa: S106
        )
        self.client.force_login(self.user)

    def test_navidrome_echo_is_dropped(self):
        """One song on one player shows once."""
        nav = [_item("Nijeke", "Achar", "Feishin")]
        pushed = [
            _item("Nijeke", "Achar", "navidrome"),
            _item("Nijeke", "Achar • Guest", "Feishin"),
            _item("Other", "Someone", "Lumae"),
        ]
        self.assertEqual(live._without_echoes(pushed, nav), pushed[2:])
        self.assertEqual(live._without_echoes(pushed[:1], []), pushed[:1])

    @override_settings(PUBLIC_URL="")
    def test_public_address_is_saved_and_used(self):
        """Shared links use the saved address."""
        self.client.post(reverse("public_url"), {"public_url": "https://ml.test/"})
        page = self.client.get(reverse("advanced"))
        self.assertContains(page, "https://ml.test/u/me/")
        self.assertEqual(
            page.wsgi_request.build_absolute_uri("/x"), "https://ml.test/x"
        )

    def test_lastfm_login_keeps_no_password(self):
        """Only the session key and name are stored."""
        reply = {"session": {"key": "sk", "name": "Darth"}}
        with (
            override_settings(LASTFM_API_KEY="k", LASTFM_SECRET="s"),  # noqa: S106
            mock.patch("listens.outbox.lastfm_call", return_value=reply),
        ):
            self.client.post(
                reverse("ml_lastfm_login"),
                {"username": "darth", "password": "hunter2-not-real"},
            )
        self.assertEqual(
            sorted(ProviderKey.objects.values_list("name", flat=True)),
            ["LASTFM_SESSION_KEY", "LASTFM_USER"],
        )

    def test_service_stays_connected_without_a_game(self):
        """The watcher counts while idle."""
        self.assertFalse(games_live.seen(self.user))
        self.client.get(
            reverse("ml_games_titles"),
            headers={"authorization": f"Token {self.user.token}"},
        )
        self.assertTrue(games_live.seen(self.user))

    def test_first_lastfm_sync_starts_after_the_koito_history(self):
        """An imported history is not fetched again."""
        listen = Listen.objects.create(
            user=self.user,
            artist="a",
            track="t",
            listened_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        ListenSource.objects.create(listen=listen, source="koito")
        with mock.patch("listens.tasks.sync_lastfm") as sync:
            tasks.sync_lastfm_job()
        self.assertEqual(
            sync.call_args.args[-1], int(listen.listened_at.timestamp()) + 1
        )

    def test_synced_lyrics_are_in_seconds(self):
        """Timed lines come out in seconds."""
        body = {
            "lyricsList": {
                "structuredLyrics": [
                    {"synced": True, "line": [{"start": 1500, "value": "a"}]}
                ]
            }
        }
        with mock.patch("listens.lyrics._call", return_value=body):
            self.assertEqual(lyrics.synced("x", "y", "1"), [[1.5, "a"]])
