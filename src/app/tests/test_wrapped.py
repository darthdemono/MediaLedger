"""Wrapped: period edges, section numbers, art order, layouts, ownership and the CLI."""

import io
import json
import tempfile
import zoneinfo
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from app import wrapped, wrapped_art, wrapped_render, wrapped_views
from listens.models import Artist, Listen, Release

pytestmark = pytest.mark.black_box

TZ = zoneinfo.ZoneInfo("Europe/Budapest")
NOW = datetime(2026, 3, 31, 15, 0, tzinfo=TZ)  # a Tuesday, after the clock change


SRGB_KNEE = 0.04


def listen(user, at, artist="Muse", track="Uprising", release="Resistance"):
    """Listen."""
    return Listen.objects.create(
        user=user,
        listened_at=at,
        artist=artist,
        track=track,
        release=release,
        name_key=f"{artist}-{track}".lower(),
        track_ms=180_000,
    )


class WrappedTests(TestCase):
    """Wrappedtests."""

    def setUp(self):
        """Make two users with listens."""
        users = get_user_model().objects
        self.user = users.create_user("u", password="p")  # noqa: S106
        self.other = users.create_user("o", password="p")  # noqa: S106
        for day in (1, 2, 3):
            listen(self.user, NOW - timedelta(days=day))
        listen(self.user, NOW - timedelta(days=1), "Queen", "=cmd", "Jazz")
        listen(self.user, NOW - timedelta(days=10))
        listen(self.other, NOW - timedelta(days=1), "Secret", "Hidden", "Private")

    def bounds(self, **params):
        """Bounds."""
        return wrapped.period(params, self.user, TZ, NOW)[2:4]

    def test_periods(self):
        """Check periods."""
        day = lambda *a: datetime(*a, tzinfo=TZ)  # noqa: E731
        self.assertEqual(self.bounds(period="week"), (day(2026, 3, 30), None))
        self.assertEqual(self.bounds(period="month"), (day(2026, 3, 1), None))
        self.assertEqual(
            self.bounds(period="last_month"), (day(2026, 2, 1), day(2026, 3, 1))
        )
        self.assertEqual(
            self.bounds(period="last_year"), (day(2025, 1, 1), day(2026, 1, 1))
        )
        custom = {"period": "custom", "from": "2026-03-01", "to": "2026-03-02"}
        self.assertEqual(self.bounds(**custom), (day(2026, 3, 1), day(2026, 3, 3)))
        self.assertEqual(self.bounds(period="7d")[0], NOW - timedelta(days=7))

    def test_bad_params(self):
        """Check bad params."""
        for params in (
            {"period": "x"},
            {"sections": "nope"},
            {"n": "0"},
            {"period": "custom", "from": "junk"},
        ):
            with self.assertRaises(wrapped.BadWrappedError):
                wrapped.build(self.user, params, TZ, now=NOW)
        with self.assertRaises(wrapped.BadWrappedError):
            wrapped_render.style({"accent": "zz"})

    def test_numbers_are_only_mine(self):
        """Check numbers are only mine."""
        names = ",".join(wrapped.MUSIC)
        lookups = wrapped.Lookups(self.user, budget=0)
        report = wrapped.build(
            self.user, {"period": "7d", "sections": names}, TZ, lookups, NOW
        )
        found = {s["key"]: s["rows"] for s in report["sections"]}
        self.assertEqual(found["top_artists"][0]["name"], "Muse")
        self.assertEqual(found["top_artists"][0]["value"], "3 plays")
        self.assertEqual(found["totals"][0]["value"], "4")
        self.assertEqual(found["streak"][0]["value"], "3 days")
        self.assertNotIn("Secret", json.dumps(report))

    def test_art_is_local_first_and_asks_once(self):
        """Check art is local first and asks once."""
        release = Release.objects.create(user=self.user, title="Jazz", key="jazz")
        get = mock.Mock()
        get.return_value.json.return_value = {"release-groups": []}
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(wrapped_art, "CACHE", Path(folder)),
            mock.patch("listens.covers.configured", return_value=False),
        ):
            release.cover_url = "https://example.invalid/a.jpg"
            release.save()
            with mock.patch(
                "app.share_card._fetch_cover", return_value=Image.new("RGB", (9, 9))
            ):
                self.assertIsNotNone(
                    wrapped_art.Art(self.user, get=get)(("release", release.pk))
                )
            get.assert_not_called()
            release.cover_url = ""
            release.save()
            (Path(folder) / f"release-{self.user.pk}-{release.pk}").unlink()
            for _ in range(2):
                wrapped_art.Art(self.user, get=get)(("release", release.pk))
            self.assertEqual(get.call_count, 1)

    def test_every_layout_and_format(self):
        """Check every layout and format."""
        with mock.patch.object(wrapped_art.Art, "__call__", return_value=None):
            for layout in wrapped_render.LAYOUTS:
                data, kind, _ = wrapped_views.export(
                    self.user, {"layout": layout, "period": "all"}, TZ, budget=0
                )
                self.assertEqual(kind, "image/png")
                size = Image.open(io.BytesIO(data)).size
                self.assertEqual(size, (1080, 1920), layout)
            for fmt in ("json", "csv", "zip"):
                data = wrapped_views.export(
                    self.user, {"fmt": fmt, "period": "all"}, TZ, budget=0
                )[0]
                self.assertTrue(data, fmt)
                if fmt == "csv":
                    self.assertIn(b"'=cmd", data)

    def test_pages_need_login(self):
        """Check pages need login."""
        self.assertEqual(self.client.get(reverse("wrapped")).status_code, 302)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("wrapped")), "What to show")
        self.assertEqual(self.client.get(reverse("wrapped_story")).status_code, 200)
        bad = self.client.get(reverse("wrapped_export"), {"period": "x"})
        self.assertEqual(bad.status_code, 400)

    def test_cli_writes_a_file(self):
        """Check cli writes a file."""
        listen(self.user, timezone.now())
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "w.json"
            call_command(
                "ml", "wrapped", "--user", "u", "--out", str(out), stdout=io.StringIO()
            )
            self.assertIn("sections", json.loads(out.read_text()))

    def test_themes_are_readable(self):
        """Every theme keeps its text readable on its panel."""

        def light(colour):
            parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
            r, g, b = (
                c / 12.92 if c <= SRGB_KNEE else ((c + 0.055) / 1.055) ** 2.4
                for c in parts
            )
            return 0.2126 * r + 0.7152 * g + 0.0722 * b

        def contrast(a, b):
            low, high = sorted((light(a), light(b)))
            return (high + 0.05) / (low + 0.05)

        self.assertGreaterEqual(len(wrapped_render.THEMES), 20)
        for name, (_, _, panel, ink, quiet, accent) in wrapped_render.THEMES.items():
            self.assertGreaterEqual(contrast(ink, panel), 4.5, name)
            self.assertGreaterEqual(contrast(quiet, panel), 3, name)
            self.assertGreaterEqual(contrast(accent, panel), 3, name)

    def test_playlist_uses_songs_navidrome_has(self):
        """Only songs the server knows go into the playlist."""
        reply = mock.Mock()
        reply.json.return_value = {
            "subsonic-response": {
                "searchResult3": {"song": [{"id": "7", "title": "Uprising"}]}
            }
        }
        with (
            mock.patch("listens.covers.configured", return_value=True),
            mock.patch("listens.covers.subsonic", return_value=reply) as call,
        ):
            count = wrapped_views.playlist(self.user, {"period": "all"}, TZ)
        self.assertEqual(count, 1)
        self.assertEqual(call.call_args.args, ("createPlaylist",))
        self.assertEqual(call.call_args.kwargs["songId"], ["7"])

    def test_iceberg_uses_listenbrainz_counts(self):
        """An artist lands in the tier of its ListenBrainz listener count."""
        Artist.objects.create(user=self.user, name="Muse", key="muse", mbid="m1")
        post = mock.Mock()
        post.return_value.json.return_value = [
            {"artist_mbid": "m1", "total_user_count": 200_000}
        ]
        lookups = wrapped.Lookups(self.user, budget=0, post=post)
        report = wrapped.build(
            self.user, {"period": "all", "sections": "iceberg"}, TZ, lookups, NOW
        )
        self.assertEqual(report["sections"][0]["rows"][0]["sub"], "Muse")
