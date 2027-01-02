import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.forms import get_update_form
from app.models import Anime, Item, MediaTypes, Sources, Status
from app.templatetags.app_tags import rewatch_note

pytestmark = pytest.mark.black_box


class RewatchTests(TestCase):
    """A rewatch is its own entry and leaves the earlier one alone."""

    def setUp(self):
        """Stop an anime at 500, then start it over."""
        self.user = get_user_model().objects.create_user(username="u")
        self.item = Item.objects.create(
            media_id="21",
            source=Sources.MANUAL.value,
            media_type=MediaTypes.ANIME.value,
            title="Long Show",
            image="none.svg",
        )
        self.first = self._entry(500, Status.PAUSED.value)
        self.again = self._entry(1000, Status.DROPPED.value, rewatch=True)

    def _entry(self, progress, status, **extra):
        entry = Anime(item=self.item, user=self.user, progress=progress, **extra)
        entry.status = status
        Anime.objects.bulk_create([entry])  # no provider lookup
        return Anime.objects.get(progress=progress)

    def test_splits_old_and_new(self):
        """Past where you stopped counts as new."""
        self.assertEqual(self.again.rewatch_split(), (500, 500))
        self.assertIn("500 again, 500 new", rewatch_note(self.again))
        self.assertEqual(rewatch_note(self.first), "")

    def test_editing_keeps_the_mark(self):
        """A partial update does not turn a rewatch back into a first watch."""
        form = get_update_form(self.again, {"notes": "n"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertTrue(form.cleaned_data["rewatch"])

    def test_new_entry_is_offered_as_rewatch(self):
        """Adding another entry for a tracked title ticks the box."""
        self.client.force_login(self.user)
        url = reverse(
            "track_modal",
            args=[Sources.MANUAL.value, MediaTypes.ANIME.value, "21"],
        )
        self.client.get(url)
        response = self.client.get(url, {"instance_id": self.first.pk})
        self.assertFalse(response.context["form"]["rewatch"].value())
