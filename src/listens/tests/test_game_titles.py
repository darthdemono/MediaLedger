"""A launcher's short name finds the game you track."""

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase

from app.models import Game, Item, MediaTypes, Sources, Status
from listens import playtime

pytestmark = pytest.mark.white_box


class TrackedTitle(TestCase):
    """playtime.tracked resolves editions and missing colons."""

    def setUp(self):
        """Track three games."""
        self.user = get_user_model().objects.create_user("u", password="x" * 12)
        titles = (
            "Bloodborne: Complete Edition Bundle",
            "Mass Effect: Andromeda",
            "Mass Effect: Legendary Edition",
        )
        items = [
            Item.objects.create(
                media_id=str(number),
                source=Sources.MANUAL.value,
                media_type=MediaTypes.GAME.value,
                title=title,
                image="http://x/y.jpg",
            )
            for number, title in enumerate(titles, 1)
        ]
        Game.objects.bulk_create(
            Game(item=item, user=self.user, status=Status.PLANNING.value)
            for item in items
        )

    def title(self, name):
        """Return the tracked title a reported name resolves to."""
        game = playtime.tracked(self.user, name)
        return game.item.title if game else None

    def test_names(self):
        """Short names match; a different subtitle never does."""
        self.assertEqual(
            self.title("Bloodborne"), "Bloodborne: Complete Edition Bundle"
        )
        self.assertEqual(self.title("Mass Effect Andromeda"), "Mass Effect: Andromeda")
        self.assertIsNone(self.title("Mass Effect: Infiltrator"))
        self.assertIsNone(self.title("Sekiro"))
        self.assertIsNone(self.title("..."))
