from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase

from app.models import Anime, Item, MediaTypes, Sources, Status
from catalog.models import Work
from integrations.imports import jellyfin
from integrations.webhooks import anime_mappings
from ledger import backfill
from ledger.models import Experience

pytestmark = pytest.mark.white_box


class ReplayTests(TestCase):
    """A played flag seen again must not start another entry."""

    def test_finished_anime_is_left_alone(self):
        """The webhook path is never reached for a completed show."""
        user = get_user_model().objects.create_user(username="u")
        item = Item.objects.create(
            media_id="7724",
            source=Sources.MAL.value,
            media_type=MediaTypes.ANIME.value,
            title="Shiki",
            image="none.svg",
        )
        Anime.objects.bulk_create(
            [Anime(item=item, user=user, progress=22, status=Status.COMPLETED.value)]
        )
        processor = MagicMock()
        with (
            patch.object(jellyfin, "_is_anime_special", return_value=False),
            patch.object(jellyfin, "_anime_place", return_value=("7724", 3)),
        ):
            result = jellyfin._import_item(
                {"Type": "Episode", "ProviderIds": {}}, user, {}, processor
            )

        self.assertIsNone(result)
        processor._process_media.assert_not_called()
        processor._handle_anime.assert_not_called()


class BulkMarkTests(TestCase):
    """Marking a season played is not watching it."""

    def test_many_in_one_minute_are_held_back(self):
        """Six flags in a minute are a mark; two an hour apart are plays."""

        def item(number, when):
            return {"Id": str(number), "UserData": {"LastPlayedDate": when}}

        items = [item(n, f"2026-12-22T22:37:0{n}Z") for n in range(6)]
        items += [item(7, "2026-12-22T20:00:00Z"), item(8, "2026-12-22T21:00:00Z")]

        self.assertEqual(jellyfin._marked_in_bulk(items), {str(n) for n in range(6)})


class DeletedEntryTests(TestCase):
    """A deleted entry leaves the diary too."""

    def test_experience_is_revoked(self):
        """Only the row whose tracker entry is gone."""
        user = get_user_model().objects.create_user(username="d")
        work = Work.objects.create(title="Shiki", kind="anime")
        gone = Experience.objects.create(
            user=user, work=work, source="yamtrack", source_ref="Anime:999"
        )

        self.assertEqual(backfill._revoke_deleted(), 1)
        gone.refresh_from_db()
        self.assertIsNotNone(gone.revoked_at)


class MappingReadTests(TestCase):
    """A sync asks for the large mapping file over and over."""

    def test_read_once_inside_a_run(self):
        """One cache read however many episodes ask for it."""
        with patch.object(anime_mappings.cache, "get", return_value={}) as read:
            with anime_mappings.held():
                anime_mappings.fetch_mapping_data()
                anime_mappings.fetch_mapping_data()
            anime_mappings.fetch_mapping_data()

        self.assertEqual(read.call_count, 2)
