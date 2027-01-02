"""Ready to play, next in order and one-tap want."""

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.models import Kind, Work
from ledger import suggest
from ledger.models import Progress
from ownership import standing
from ownership.models import Availability, Entitlement
from relations import map as tree_map
from relations.models import Franchise, FranchiseMembership
from social import wants

pytestmark = pytest.mark.black_box


class IdeaTests(TestCase):
    """What the servers hold, what comes next, and wanting from a row."""

    def setUp(self):
        """Log a user in."""
        self.user = get_user_model().objects.create_user("x", password="x")  # noqa: S106
        self.client.force_login(self.user)

    def _work(self, title, date="2000-01-01", kind=Kind.MOVIE):
        return Work.objects.create(kind=kind, title=title, first_release_date=date)

    def test_server_copies_count_as_ready(self):
        """A mirrored title is labelled and passes the owned filter."""
        film = self._work("Held")
        Availability.objects.create(
            user=self.user,
            work=film,
            system="jellyfin",
            system_item_id="1",
            last_seen=timezone.now(),
        )
        game = self._work("Bought", kind=Kind.GAME)
        Entitlement.objects.create(
            user=self.user, work=game, store="steam", kind="purchase"
        )
        wants.add_want(self.user, film)
        self.assertEqual(
            standing.on_hand(self.user, [film.pk, game.pk]),
            {film.pk: "on Jellyfin", game.pk: "owned on Steam"},
        )
        rows = suggest.what_next(self.user, owned_only=True)
        self.assertEqual({r["work"] for r in rows}, {film, game})

    def test_next_in_order(self):
        """After a finished entry comes the first released, unfinished one."""
        node = Franchise.objects.create(name="Saga")
        one, two = self._work("One"), self._work("Two", "2001-01-01")
        later = self._work("Later", "2999-01-01")
        for work in (one, two, later):
            FranchiseMembership.objects.create(franchise=node, work=work)
        self.assertIsNone(tree_map.next_after(self.user, one))
        Progress.objects.create(user=self.user, work=one, status="Completed")
        self.assertEqual(tree_map.next_after(self.user, one)["work"], two)
        self.assertContains(
            self.client.get(reverse("ml_work", args=[one.pk])), "Next in order"
        )
        Progress.objects.create(user=self.user, work=two, status="Completed")
        self.assertIsNone(tree_map.next_after(self.user, one))

    def test_want_button_on_catch_up(self):
        """A catch-up row offers Want once, then shows it is wanted."""
        node = Franchise.objects.create(name="Saga")
        seen = self._work("Seen")
        new = self._work("New", timezone.localdate())
        for work in (seen, new):
            FranchiseMembership.objects.create(franchise=node, work=work)
        Progress.objects.create(user=self.user, work=seen, status="Completed")
        url = reverse("ml_catch_up")
        self.assertContains(self.client.get(url), "+ Want")
        response = self.client.post(
            reverse("ml_want_add", args=[new.pk]), {"next": url}
        )
        self.assertRedirects(response, url)
        page = self.client.get(url)
        self.assertNotContains(page, "+ Want")
        self.assertContains(page, "wanted")
