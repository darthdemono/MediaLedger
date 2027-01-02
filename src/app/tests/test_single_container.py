import tempfile

import pytest
from django.test import SimpleTestCase

from config.filecache import FileCache

pytestmark = pytest.mark.white_box


class FileCacheTests(SimpleTestCase):
    """The disk cache answers the calls made on the Redis one."""

    def test_ttl_and_clear(self):
        """A set key has a ttl; clearing counts it."""
        with tempfile.TemporaryDirectory() as folder:
            cache = FileCache(folder, {})
            cache.set("search_a", 1, 60)

            self.assertGreater(cache.ttl("search_a"), 50)
            self.assertEqual(cache.ttl("missing"), 0)
            self.assertEqual(cache.delete_pattern("search_*"), 1)
            self.assertIsNone(cache.get("search_a"))
