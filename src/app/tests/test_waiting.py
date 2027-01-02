"""Waiting: caught up, and the rest is not out yet."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app import upnext
from app.models import Anime, Item, MediaTypes, Sources, Status
from events.models import Event

pytestmark = pytest.mark.black_box


class Waiting(TestCase):
    """A waiting title is quiet until something new is out."""

    def setUp(self):
        """Track one anime, caught up at episode 2."""
        self.user = get_user_model().objects.create_user("u", password="x" * 12)
        self.item = Item.objects.create(
            media_id="1",
            source=Sources.MANUAL.value,
            media_type=MediaTypes.ANIME.value,
            title="Long Show",
            image="http://x/y.jpg",
        )
        Anime.objects.bulk_create(
            [
                Anime(
                    item=self.item,
                    user=self.user,
                    status=Status.WAITING.value,
                    progress=2,
                )
            ]
        )

    def release(self, number, days):
        """Add an episode airing this many days from now."""
        Event.objects.create(
            item=self.item,
            content_number=number,
            datetime=timezone.now() + timedelta(days=days),
        )

    def test_up_next_only_when_something_is_out(self):
        """An episode in the future keeps it off Up next; an aired one lists it."""
        self.release(3, 3)
        self.assertEqual(upnext.up_next(self.user), [])
        Event.objects.all().delete()
        self.release(3, -1)
        self.assertEqual([row["next"] for row in upnext.up_next(self.user)], [3])

    def test_home_has_a_waiting_shelf(self):
        """The shelf shows only when something is waiting."""
        self.client.force_login(self.user)
        keys = [
            s["key"] for s in self.client.get(reverse("home")).context["home_sections"]
        ]
        self.assertIn(Status.WAITING.value, keys)
        Anime.objects.all().delete()
        keys = [
            s["key"] for s in self.client.get(reverse("home")).context["home_sections"]
        ]
        self.assertNotIn(Status.WAITING.value, keys)
