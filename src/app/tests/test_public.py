"""The public side: home, music and llms.txt follow profile_private."""

from django.test import TestCase
from django.urls import reverse

from app import platforms
from users.models import User


class PublicTests(TestCase):
    """Private profiles are 404 to visitors; public ones render."""

    def setUp(self):
        """Create a user."""
        self.user = User.objects.create_user(username="joy", password="x")  # noqa: S106

    def test_private_is_hidden(self):
        """A private profile is a 404 for an anonymous visitor."""
        for name in ("public_home", "public_music"):
            self.assertEqual(
                self.client.get(reverse(name, args=["joy"])).status_code, 404
            )

    def test_public_pages_render(self):
        """A public profile shows home, music and JSON-LD."""
        self.user.profile_private = False
        self.user.save()
        home = self.client.get(reverse("public_home", args=["joy"]))
        self.assertContains(home, "application/ld+json")
        self.assertEqual(
            self.client.get(reverse("public_music", args=["joy"])).status_code, 200
        )


class JournalLibraryTests(TestCase):
    """The public Journal and Library follow privacy and hidden entries."""

    def test_private_journal_and_library_are_404(self):
        """Visitors get nothing from a private profile."""
        User.objects.create_user(username="joy", password="x")  # noqa: S106
        for name in ("public_journal", "public_library"):
            self.assertEqual(
                self.client.get(reverse(name, args=["joy"])).status_code, 404
            )

    def test_public_journal_overview_renders(self):
        """A public profile shows the period tabs."""
        user = User.objects.create_user(username="joy", password="x")  # noqa: S106
        user.profile_private = False
        user.save()
        page = self.client.get(reverse("public_journal", args=["joy"]) + "?period=all")
        self.assertContains(page, "All time")
        self.assertEqual(
            self.client.get(reverse("public_library", args=["joy"])).status_code, 200
        )


class PlatformTests(TestCase):
    """IGDB platform names become filterable systems."""

    def test_buckets(self):
        """Windows and consoles are told apart."""
        got = platforms.buckets(["PC (Microsoft Windows)", "PlayStation 5", "Linux"])
        self.assertEqual(got, ["windows", "linux", "playstation"])
        self.assertEqual(platforms.pack(got), ",windows,linux,playstation,")
