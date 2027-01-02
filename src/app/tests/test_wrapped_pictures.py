"""Saved pictures: replace, hide, reset and promote, per user."""

import io
import tempfile
import zoneinfo

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from app import wrapped_art, wrapped_views
from listens.models import Listen

pytestmark = pytest.mark.black_box

TZ = zoneinfo.ZoneInfo("Europe/Budapest")
RED = (250, 0, 0)


def red():
    """Make a plain red picture file."""
    out = io.BytesIO()
    Image.new("RGB", (40, 40), RED).save(out, "PNG")
    return out.getvalue()


class Pictures(TestCase):
    """What the user decides beats what is found."""

    def setUp(self):
        """One listen and a private folder for pictures."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(WRAPPED_PICTURES=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        users = get_user_model().objects
        self.user = users.create_user("u", password="p")  # noqa: S106
        self.other = users.create_user("o", password="p")  # noqa: S106
        Listen.objects.create(
            user=self.user,
            listened_at=timezone.now(),
            artist="Muse",
            track="Uprising",
            release="Resistance",
            name_key="muse-uprising",
        )
        self.client.force_login(self.user)
        self.url = reverse("wrapped_pictures") + "?sections=top_artists"

    def send(self, **data):
        """Post one change."""
        return self.client.post(self.url, data)

    def picture(self, user=None):
        """Return what the drawing gets for the artist."""
        art = wrapped_art.Art(user or self.user, budget=0)
        return art(("artist", "Muse"))

    def test_collage_lists_every_page_of_pictures(self):
        """A grid can include more rows than the requested list or a picture page."""
        Listen.objects.bulk_create(
            Listen(
                user=self.user,
                listened_at=timezone.now(),
                artist=f"Band {i}",
                track="Song",
                name_key=f"band{i}",
            )
            for i in range(60)
        )
        url = self.url + "&layout=collage&cols=10&rows=10"
        first = self.client.get(url)
        self.assertContains(first, "Next pictures")
        second = self.client.get(url + "&picture_page=2")
        self.assertContains(second, "Previous pictures")
        keys = [
            row["key"] for reply in (first, second) for row in reply.context["rows"]
        ]
        self.assertIn("artist:Muse", keys)
        self.assertEqual(len(set(keys)), 62)

    def test_replace_hide_reset(self):
        """Each choice is what gets drawn, and only for its owner."""
        upload = SimpleUploadedFile("a.png", red(), "image/png")
        reply = self.send(key="artist:Muse", action="upload", file=upload)
        self.assertEqual(reply.status_code, 302)
        self.assertGreater(self.picture().getpixel((5, 5))[0], 200)
        self.assertIsNone(self.picture(self.other))
        self.assertContains(self.client.get(self.url), "(changed)")
        self.send(key="artist:Muse", action="lead")
        self.assertTrue(wrapped_art.chosen(self.user, "lead")[1])
        self.send(key="artist:Muse", action="hide")
        self.assertIsNone(self.picture())
        self.send(key="artist:Muse", action="reset")
        self.assertFalse(wrapped_art.chosen(self.user, "artist:Muse")[0])

    def test_bad_requests(self):
        """Not a picture, no action and no name are refused."""
        junk = SimpleUploadedFile("a.png", b"junk", "image/png")
        for data in (
            {"key": "lead", "action": "upload", "file": junk},
            {"key": "lead", "action": "upload"},
            {"key": "", "action": "hide"},
            {"key": "lead", "action": "x"},
        ):
            self.assertEqual(self.send(**data).status_code, 400, data)

    def test_cli_has_the_same_choices(self):
        """Command line: hide, then list."""
        out = io.StringIO()
        for data in (["picture=lead", "hide=1"], ["pictures=1"]):
            call_command("ml", "wrapped", user="u", data=data, stdout=out)
        self.assertEqual(wrapped_art.chosen(self.user, "lead"), (True, None))
        self.assertIn('"changed": true', out.getvalue())
        self.assertTrue(wrapped_views.pictures(self.user, {}, TZ, budget=0))
