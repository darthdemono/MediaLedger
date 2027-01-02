"""Rewatching is a status: a second pass that never rewrites the first."""

from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app import config
from app.models import Anime, Item, MediaTypes, Season, Sources, Status

pytestmark = pytest.mark.black_box


class Rewatching(TestCase):
    """Starting, passing the old mark and finishing a second pass."""

    def setUp(self):
        """Log in with a finished twelve-part show."""
        self.user = get_user_model().objects.create_user("r", password="r")  # noqa: S106
        self.client.force_login(self.user)
        self.item = Item.objects.create(
            media_id="5",
            source=Sources.MAL.value,
            media_type=MediaTypes.ANIME.value,
            title="Twice",
            image="http://example.com/a.jpg",
        )
        for target, value in (
            ("app.providers.services.get_media_metadata", {"max_progress": 24}),
            ("app.models.Item.fetch_releases", None),
        ):
            patcher = patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _entry(self, status, progress, **more):
        return Anime.objects.create(
            user=self.user,
            item=self.item,
            status=status,
            progress=progress,
            **more,
        )

    def test_rewatching_a_finished_entry_keeps_it(self):
        """The finished entry stays; a second one starts from zero."""
        first = self._entry(Status.IN_PROGRESS.value, 12)
        Anime.objects.filter(pk=first.pk).update(status=Status.COMPLETED.value)
        self.client.post(
            reverse("media_save"),
            {
                "media_id": "5",
                "source": "mal",
                "media_type": "anime",
                "instance_id": first.pk,
                "status": Status.REWATCHING.value,
                "progress": "12",
            },
        )
        first.refresh_from_db()
        second = Anime.objects.exclude(pk=first.pk).get()
        self.assertEqual(first.status, Status.COMPLETED.value)
        self.assertEqual(
            (second.status, second.progress, second.rewatch),
            (Status.REWATCHING.value, 0, True),
        )

    def test_past_the_old_mark_is_in_progress(self):
        """Going over old ground rewatches; new ground is in progress."""
        self._entry(Status.DROPPED.value, 6)
        entry = self._entry(Status.REWATCHING.value, 0)
        entry.progress = 6
        entry.save()
        self.assertEqual(entry.status, Status.REWATCHING.value)
        entry.progress = 7
        entry.save()
        self.assertEqual(entry.status, Status.IN_PROGRESS.value)
        entry.progress = 24
        entry.save()
        self.assertEqual(entry.status, Status.COMPLETED.value)
        self.assertTrue(entry.rewatch)

    def test_add_one_on_a_season_without_episodes(self):
        """A hand-made season with no episodes left does nothing, not a crash."""
        season = Season(
            item=Item(source=Sources.MANUAL.value, media_id="9", season_number=1),
            user=self.user,
        )
        with patch(
            "app.providers.services.get_media_metadata",
            return_value={"episodes": []},
        ):
            self.assertIsNone(season.increase_progress())

    def test_shelf_and_words(self):
        """Home has a shelf for it, and each medium says it its own way."""
        self.assertNotIn(
            Status.REWATCHING.value,
            [
                s["key"]
                for s in self.client.get(reverse("home")).context["home_sections"]
            ],
        )
        self._entry(Status.REWATCHING.value, 1)
        keys = [
            s["key"] for s in self.client.get(reverse("home")).context["home_sections"]
        ]
        self.assertIn(Status.REWATCHING.value, keys)
        for media_type, word in (
            ("anime", "Rewatching"),
            ("manga", "Rereading"),
            ("game", "Replaying"),
        ):
            labels = dict(config.statuses_for(media_type))
            self.assertEqual(str(labels[Status.REWATCHING.value]), word)
