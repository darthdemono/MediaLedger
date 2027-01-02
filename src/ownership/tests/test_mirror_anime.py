from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase

from catalog.models import ExternalId, Work
from ownership import jellyfin
from ownership.models import Availability

pytestmark = pytest.mark.white_box


class AnimeMirrorTests(TestCase):
    """A series on the server holds the MAL entries of the same show."""

    def test_mal_anime_is_held(self):
        """Matched through the TVDB id, not TMDB."""
        user = get_user_model().objects.create_user(username="u")
        work = Work.objects.create(title="Shiki", kind="anime")
        ExternalId.objects.create(work=work, namespace="mal:anime", value="7724")
        mapping = {"tvdb_show:172941:s1": {"mal:7724": {"1-22": "1-22"}}}
        items = [{"Id": "abc", "Type": "Series", "ProviderIds": {"Tvdb": "172941"}}]
        with patch.object(
            jellyfin.anime_mappings, "fetch_mapping_data", return_value=mapping
        ):
            jellyfin.mirror(items, user, lists=False)

        self.assertEqual(Availability.objects.get().work, work)
