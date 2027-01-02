"""Komga reading progress sync tests."""

from unittest import mock

import pytest
from django.test import TestCase, override_settings

from app.models import Book, Comic, Manga, Status
from integrations import komga
from users.models import User

pytestmark = pytest.mark.white_box


class _FakeReply:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


class KomgaSyncTests(TestCase):
    """Sync maps Komga libraries to Book/Comic/Manga and updates progress."""

    def setUp(self):
        """Create a test user."""
        self.user = User.objects.create_user(username="reader", password="pw")  # noqa: S106

    def test_unconfigured_does_nothing(self):
        """Without KOMGA_URL/KOMGA_API_KEY, sync makes no HTTP calls."""
        with override_settings(KOMGA_URL="", KOMGA_API_KEY=""):
            get, post = mock.Mock(), mock.Mock()
            self.assertEqual(
                komga.sync(self.user, get=get, post=post),
                {"created": 0, "updated": 0},
            )
            get.assert_not_called()
            post.assert_not_called()

    @override_settings(KOMGA_URL="http://komga:25600", KOMGA_API_KEY="k")
    def test_sync_maps_libraries_and_status(self):
        """Completed books, in-progress comics, and manga are synced properly."""

        def fake_get(url, headers, timeout):  # noqa: ARG001
            return _FakeReply(
                [
                    {"id": "lib-b", "name": "Books"},
                    {"id": "lib-c", "name": "Comic"},
                    {"id": "lib-m", "name": "Manga"},
                ]
            )

        def fake_post(url, params, json, headers, timeout):  # noqa: ARG001
            return _FakeReply(
                {
                    "last": True,
                    "content": [
                        {
                            "id": "s1",
                            "libraryId": "lib-b",
                            "name": "Algorithms Unlocked",
                            "booksCount": 1,
                            "booksReadCount": 1,
                            "booksInProgressCount": 0,
                        },
                        {
                            "id": "s2",
                            "libraryId": "lib-c",
                            "name": "Saga",
                            "booksCount": 10,
                            "booksReadCount": 3,
                            "booksInProgressCount": 1,
                        },
                        {
                            "id": "s3",
                            "libraryId": "lib-m",
                            "name": "Unread Manga",
                            "booksCount": 5,
                            "booksReadCount": 0,
                            "booksInProgressCount": 0,
                        },
                    ],
                }
            )

        counts = komga.sync(self.user, get=fake_get, post=fake_post)
        self.assertEqual(counts, {"created": 2, "updated": 2})

        book = Book.objects.get(user=self.user)
        self.assertEqual(book.item.title, "Algorithms Unlocked")
        self.assertEqual(book.progress, 1)
        self.assertEqual(book.status, Status.COMPLETED.value)

        comic = Comic.objects.get(user=self.user)
        self.assertEqual(comic.item.title, "Saga")
        self.assertEqual(comic.progress, 3)
        self.assertEqual(comic.status, Status.IN_PROGRESS.value)

        self.assertFalse(Manga.objects.filter(user=self.user).exists())
