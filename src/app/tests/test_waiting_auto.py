"""Waiting comes and goes by itself."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from app import waiting
from app.models import Anime, Item, MediaTypes, Sources, Status
from events.models import Event

pytestmark = pytest.mark.white_box


@override_settings(TIME_ZONE="Europe/Budapest")  # a zone ahead of UTC
class AutomaticWaiting(TestCase):
    """Catching up parks an entry; a new episode brings it back."""

    def setUp(self):
        """Make an ongoing show: two episodes out, a third announced."""
        self.user = get_user_model().objects.create_user("w", password="w")  # noqa: S106
        self.item = Item.objects.create(
            media_id="21",
            source=Sources.MAL.value,
            media_type=MediaTypes.ANIME.value,
            title="Long one",
            image="http://example.com/a.jpg",
        )
        now = timezone.now()
        for number, days in ((1, -14), (2, -7), (3, 7)):
            Event.objects.create(
                item=self.item,
                content_number=number,
                datetime=now + timedelta(days=days),
            )
        patcher = patch(
            "app.providers.services.get_media_metadata",
            return_value={"max_progress": None},
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        releases = patch.object(Item, "fetch_releases")
        releases.start()
        self.addCleanup(releases.stop)

    def _watching(self, progress):
        return Anime.objects.create(
            user=self.user,
            item=self.item,
            status=Status.IN_PROGRESS.value,
            progress=progress,
        )

    def _air_third(self):
        Event.objects.filter(content_number=3).update(datetime=timezone.now())

    def test_catch_up_then_new_episode(self):
        """Caught up waits; the next episode makes it in progress again."""
        entry = self._watching(1)
        self.assertEqual(entry.status, Status.IN_PROGRESS.value)
        entry.progress = 2
        entry.save()
        self.assertEqual(entry.status, Status.WAITING.value)
        self.assertEqual(waiting.wake(), 0)
        self._air_third()
        self.assertEqual(waiting.wake(), 1)
        entry.refresh_from_db()
        self.assertEqual(entry.status, Status.IN_PROGRESS.value)

    def test_hand_picked_statuses_stay(self):
        """Nothing new means a status chosen by hand is left alone."""
        behind = self._watching(1)
        behind.status = Status.WAITING.value  # waiting for the whole season
        behind.save()
        self.assertEqual(waiting.wake(), 0)
        behind.status = Status.IN_PROGRESS.value
        behind.save()
        behind.refresh_from_db()
        self.assertEqual(behind.status, Status.IN_PROGRESS.value)

    def test_added_as_waiting_stays_waiting(self):
        """Adding by hand keeps the status that was picked."""
        entry = Anime.objects.create(
            user=self.user, item=self.item, status=Status.WAITING.value
        )
        self.assertEqual(entry.status, Status.WAITING.value)

    def test_nothing_announced_stays_in_progress(self):
        """Caught up with no more announced is not waiting."""
        Event.objects.filter(content_number=3).delete()
        self.assertEqual(self._watching(2).status, Status.IN_PROGRESS.value)
