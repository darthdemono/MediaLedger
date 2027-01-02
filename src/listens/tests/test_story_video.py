"""The story video and picking lyrics for a comment."""

import json
import shutil
import subprocess
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock, skipUnless

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings

from app import share_card
from listens import lyrics, pages_lyrics, video
from listens.models import Note, Take, Track

pytestmark = pytest.mark.black_box

LINES = [[0.0, "first line"], [2.0, ""], [4.0, "a much longer line " * 5]]


class StoryVideoTests(TestCase):
    """The video is made from a still card and moving lines."""

    def setUp(self):
        """Make one song with a comment."""
        self.user = get_user_model().objects.create_user(username="v")
        self.track = Track.objects.create(
            user=self.user, title="Song", artist_text="Band", key="band song"
        )

    def test_lines_scroll_between_timestamps(self):
        """The box rests on a line and slides to the next one."""
        self.assertEqual(video._position(LINES, 1.0), 0)
        self.assertEqual(video._position(LINES, 3.0), 1)
        self.assertTrue(0 < video._position(LINES, 2.1) < 1)
        self.assertEqual(lyrics.MAX_PICK, 5)

    def test_song_details_come_from_navidrome(self):
        """Artists, composer and file facts make one card row each."""
        song = {
            "artists": [{"name": "A"}, {"name": "B"}],
            "contributors": [{"role": "composer", "artist": {"name": "C"}}],
            "suffix": "flac",
            "bitRate": 900,
            "bitDepth": 16,
            "samplingRate": 44100,
        }
        with (
            mock.patch.object(lyrics.covers, "configured", return_value=True),
            mock.patch.object(lyrics, "_find", return_value="1"),
            mock.patch.object(lyrics, "_call", return_value={"song": song}),
        ):
            rows = lyrics.details(self.track, ["artists", "composer", "file"])
        self.assertEqual(rows[:2], ["Artists: A, B", "Composer: C"])
        self.assertIn("16-bit", rows[2])
        self.assertIn("44.1 kHz", rows[2])
        media, _cover = lyrics.card(self.track, ["line"], "")
        plain = share_card.render(media, self.user, story=True)
        media.card_rows = rows
        self.assertNotEqual(share_card.render(media, self.user, story=True), plain)

    def test_artists_match_across_joiners(self):
        """A play saying "A with B" finds the file credited to both."""
        found = {
            "searchResult3": {
                "song": [
                    {
                        "id": "9",
                        "title": "Song",
                        "artist": "A / B",
                        "artists": [{"name": "A"}, {"name": "B"}],
                    }
                ]
            }
        }
        with mock.patch.object(lyrics, "_call", return_value=found):
            self.assertEqual(lyrics._find("Song", ["a with b"]), "9")

    @override_settings(NAVIDROME_URL="http://nav", NAVIDROME_API_KEY="k")
    def test_the_command_line_makes_the_same_card(self):
        """The ml card command runs the share page and writes the file."""
        Note.objects.create(user=self.user, track=self.track, text="my words")
        out = StringIO()
        with tempfile.TemporaryDirectory() as folder:
            path = f"{folder}/c.png"
            with mock.patch.object(lyrics, "fetch", return_value=[]):
                call_command(
                    "ml",
                    "card",
                    "--user",
                    "v",
                    "--track",
                    "Song",
                    "--commentary",
                    "--out",
                    path,
                    stdout=out,
                )
            self.assertEqual(Path(path).read_bytes()[1:4], b"PNG")
        self.assertTrue(json.loads(out.getvalue())["ok"])

    def test_commentary_carries_your_rating(self):
        """The song's rating goes on the card with your words, and only then."""
        Take.objects.create(user=self.user, track=self.track, rating=9, text="w")
        for mode, score in (("commentary", 9), ("lyrics", None)):
            media, _cover = lyrics.card(self.track, ["a"], "")
            request = RequestFactory().get("/", {"mode": mode})
            request.user = self.user
            pages_lyrics._add_details(request, self.track, media)
            self.assertEqual(media.score, score)

    def test_the_asked_note_wins(self):
        """Sharing from a comment uses that comment."""
        old = Note.objects.create(user=self.user, track=self.track, text="old")
        Note.objects.create(user=self.user, track=self.track, text="new")
        self.assertEqual(lyrics.commentary(self.user, self.track, old.pk), "old")

    @skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_the_song_is_mixed_in(self):
        """With a song file the video carries an AAC track."""
        tone = subprocess.run(  # noqa: S603
            [
                *("ffmpeg", "-loglevel", "error", "-f", "lavfi"),
                *("-i", "sine=duration=3", "-f", "wav", "-"),
            ],
            capture_output=True,
            check=True,
        ).stdout
        media, _cover = lyrics.card(self.track, [], "")
        with mock.patch.object(video, "SECONDS", (1, 60)):
            data = video.render(media, self.user, LINES, 0.5, 1, sound=tone)
        self.assertIn(b"mp4a", data)

    @skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_a_still_video_of_commentary_only(self):
        """Without lyrics your words take the card, and a video comes out."""
        media, _cover = lyrics.card(self.track, [], "my words")
        self.assertEqual(media.notes, "my words")
        png = share_card.render(media, self.user, story=True)
        with mock.patch.object(video, "SECONDS", (1, 60)):
            data = video.still(png, 0, 1)
        self.assertEqual(data[4:8], b"ftyp")

    def test_start_time_forms(self):
        """Seconds and m:ss are read; anything else is refused."""
        self.assertEqual(pages_lyrics._seconds_in("1:23"), 83)
        self.assertEqual(pages_lyrics._seconds_in("83"), 83)
        self.assertIsNone(pages_lyrics._seconds_in("soon"))

    @skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_an_mp4_comes_out(self):
        """A short render produces a playable container."""
        media, _cover = lyrics.card(self.track, [], "my words")
        with mock.patch.object(video, "SECONDS", (1, 60)):
            data = video.render(media, self.user, LINES, 1.5, 1)
        self.assertEqual(data[4:8], b"ftyp")
