"""Open every page with tracked data of every type: no page may crash."""

from unittest import mock

import requests
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import URLPattern, get_resolver, reverse
from django.utils import timezone
from simple_history.utils import bulk_create_with_history

from app.models import BasicMedia, Item, MediaTypes, Status
from listens.models import Listen

TYPES = [t for t in MediaTypes.values if t not in ("season", "episode")]
# Addresses that sign out, leave the site, or are not pages.
SKIP = ("logout", "admin", "accounts/", "api/", "apis/", "oauth", "select2", "health")


def plain_paths(patterns=None, prefix=""):
    """Yield every address that needs no argument."""
    for entry in patterns if patterns is not None else get_resolver().url_patterns:
        route = prefix + str(entry.pattern)
        if "<" in route or "(" in route:
            continue
        if isinstance(entry, URLPattern):
            yield "/" + route.lstrip("^").rstrip("$\\Z")
        else:
            yield from plain_paths(entry.url_patterns, route)


class EveryPageTests(TestCase):
    """One owner who tracks one title of each type, with no network."""

    @classmethod
    def setUpTestData(cls):
        """Track a title per type and hear one song."""
        cls.user = get_user_model().objects.create_superuser(
            "u",
            password="p",  # noqa: S106
        )
        cls.items = {}
        for kind in TYPES:
            item = Item.objects.create(
                media_id="1",
                source="manual",
                media_type=kind,
                title=f"My {kind}",
                image="https://example.invalid/i.jpg",
            )
            model = BasicMedia.objects.get_queryset().model._meta.apps.get_model(
                "app", kind
            )
            bulk_create_with_history(
                [model(user=cls.user, item=item, status=Status.COMPLETED.value)],
                model,
            )
            cls.items[kind] = item
        Listen.objects.create(
            user=cls.user, artist="A", track="T", listened_at=timezone.now()
        )

    def setUp(self):
        """Log in and cut the network."""
        self.client.force_login(self.user)
        offline = mock.patch.object(
            requests.sessions.Session,
            "request",
            side_effect=requests.exceptions.ConnectionError("offline"),
        )
        offline.start()
        self.addCleanup(offline.stop)

    def check(self, url, data=None):
        """Fail when a page answers with a server error."""
        with self.subTest(url=url, data=data):
            response = self.client.get(url, data or {})
            self.assertLess(response.status_code, 500)

    def test_pages_without_arguments(self):
        """Home, journal, settings, libraries and the rest."""
        for path in sorted(set(plain_paths())):
            if not any(word in path for word in SKIP):
                self.check(path)

    def test_lists_title_pages_and_edit_screens(self):
        """Each type: its list in both layouts, its page and its edit screen."""
        for kind in self.items:
            for layout in ("grid", "table"):
                self.check(reverse("medialist", args=["u", kind]), {"layout": layout})
            self.check(reverse("media_details", args=["manual", kind, "1", "t"]))
            self.check(reverse("track_modal", args=["manual", kind, "1"]))
            self.check(reverse("history_modal", args=["manual", kind, "1"]))

    def test_search_with_tracked_and_new_results(self):
        """The crash that reached the live server: a tracked search result."""
        for kind in TYPES:
            results = [
                {
                    "media_id": media_id,
                    "source": "manual",
                    "media_type": kind,
                    "title": "My " + kind,
                    "image": "x",
                }
                for media_id in ("1", "2")
            ]
            found = {
                "page": 1,
                "total_pages": 1,
                "total_results": 2,
                "results": results,
            }
            with mock.patch("app.providers.services.search", return_value=found):
                self.check(reverse("search"), {"media_type": kind, "q": "my"})
