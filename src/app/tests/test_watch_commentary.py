"""The watch commentary page lists comments on films, shows and episodes."""

from unittest import mock

from django.test import TestCase
from django.urls import reverse

from app.models import Item, MediaTypes, Movie, Sources, Status
from users.models import User


class WatchCommentaryTests(TestCase):
    """Only your own non-empty comments show up, each with a share card."""

    def setUp(self):
        """Keep the provider out of it."""
        patch = mock.patch(
            "app.providers.services.get_media_metadata",
            return_value={"max_progress": 1},
        )
        patch.start()
        self.addCleanup(patch.stop)

    def test_lists_own_comments(self):
        """A commented film shows with its card link; a stranger's does not."""
        me = User.objects.create_user(username="me", password="x")  # noqa: S106
        other = User.objects.create_user(username="ot", password="x")  # noqa: S106
        for owner, notes in ((me, "Great ending."), (other, "Secret."), (me, "")):
            item = Item.objects.create(
                media_id=f"{owner.id}{len(notes)}",
                source=Sources.TMDB.value,
                media_type=MediaTypes.MOVIE.value,
                title=f"Film {owner.username} {len(notes)}",
                image="x",
            )
            Movie.objects.create(
                item=item, user=owner, status=Status.COMPLETED.value, notes=notes
            )
        self.client.force_login(me)
        page = self.client.get(reverse("watch_commentary"))
        self.assertContains(page, "Great ending.")
        self.assertContains(page, "/media/share/movie/")
        self.assertNotContains(page, "Secret.")
        self.assertEqual(len(page.context["rows"]), 1)
