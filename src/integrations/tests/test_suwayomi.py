"""Two-way Suwayomi GraphQL sync tests."""

from unittest import mock

import pytest
from django.test import TestCase, override_settings

from app.models import Item, Manga, MediaTypes, Sources, Status
from integrations import suwayomi
from users.models import User

pytestmark = pytest.mark.white_box


class _FakeReply:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


class SuwayomiSyncTests(TestCase):
    """Pull, push, and unconfigured behavior against canned GraphQL replies."""

    def setUp(self):
        """Create a test user."""
        self.user = User.objects.create_user(username="reader", password="pw")  # noqa: S106

    def test_unconfigured_does_nothing(self):
        """With no SUWAYOMI_URL set, sync returns zeros without calling HTTP."""
        with override_settings(SUWAYOMI_URL=""):
            post = mock.Mock()
            result = suwayomi.sync(self.user, post=post)
            self.assertEqual(
                result, {"pulled": 0, "created": 0, "pushed": 0, "chapters_marked": 0}
            )
            post.assert_not_called()

    @override_settings(SUWAYOMI_URL="http://suwayomi:4567")
    def test_pull_creates_and_updates_progress(self):
        """Unread chapters are counted; completed series promotes status."""
        calls = []

        def fake_post(url, json, auth, timeout):  # noqa: ARG001
            calls.append(json)
            return _FakeReply(
                {
                    "data": {
                        "mangas": {
                            "nodes": [
                                {
                                    "id": 7,
                                    "title": "Black Clover",
                                    "chapters": {
                                        "nodes": [
                                            {
                                                "id": 1,
                                                "chapterNumber": 1,
                                                "isRead": True,
                                            },
                                            {
                                                "id": 2,
                                                "chapterNumber": 2,
                                                "isRead": True,
                                            },
                                            {
                                                "id": 3,
                                                "chapterNumber": 3,
                                                "isRead": False,
                                            },
                                        ]
                                    },
                                }
                            ]
                        }
                    }
                }
            )

        counts = suwayomi.sync(self.user, post=fake_post)
        self.assertEqual(counts["created"], 1)
        self.assertEqual(counts["pulled"], 1)
        self.assertEqual(counts["pushed"], 0)
        manga = Manga.objects.get(user=self.user)
        self.assertEqual(manga.item.title, "Black Clover")
        self.assertEqual(manga.progress, 2)
        self.assertEqual(manga.status, Status.IN_PROGRESS.value)

    @override_settings(SUWAYOMI_URL="http://suwayomi:4567")
    def test_push_marks_unread_chapters_up_to_local_progress(self):
        """Higher MediaLedger progress pushes updateChapter mutations."""
        item = Item.objects.create(
            media_id="suwayomi:9",
            source=Sources.MANUAL.value,
            media_type=MediaTypes.MANGA.value,
            title="One Piece",
            image="none",
        )
        Manga.objects.create(
            user=self.user,
            item=item,
            status=Status.IN_PROGRESS.value,
            progress=3,
        )
        calls = []

        def fake_post(url, json, auth, timeout):  # noqa: ARG001
            calls.append(json)
            if "LibraryMangas" in json["query"]:
                return _FakeReply(
                    {
                        "data": {
                            "mangas": {
                                "nodes": [
                                    {
                                        "id": 9,
                                        "title": "One Piece",
                                        "chapters": {
                                            "nodes": [
                                                {
                                                    "id": 10,
                                                    "chapterNumber": 1,
                                                    "isRead": True,
                                                },
                                                {
                                                    "id": 11,
                                                    "chapterNumber": 2,
                                                    "isRead": False,
                                                },
                                                {
                                                    "id": 12,
                                                    "chapterNumber": 3,
                                                    "isRead": False,
                                                },
                                                {
                                                    "id": 13,
                                                    "chapterNumber": 4,
                                                    "isRead": False,
                                                },
                                            ]
                                        },
                                    }
                                ]
                            }
                        }
                    }
                )
            return _FakeReply(
                {"data": {"updateChapter": {"chapter": {"isRead": True}}}}
            )

        counts = suwayomi.sync(self.user, post=fake_post)
        self.assertEqual(counts["pushed"], 1)
        self.assertEqual(counts["chapters_marked"], 2)
        marked_ids = [c["variables"]["id"] for c in calls[1:]]
        self.assertEqual(marked_ids, [11, 12])

    @override_settings(
        SUWAYOMI_URL="http://suwayomi:4567",
        SUWAYOMI_USERNAME="reader",
        SUWAYOMI_PASSWORD="pw",  # noqa: S106
    )
    def test_simple_login_session_extracts_csrf_token(self):
        """SIMPLE_LOGIN posts user, pass, and csrf-token to /login.html."""
        session = mock.Mock()
        session.cookies = {"JSESSIONID": "abc"}
        session.get.return_value = mock.Mock(
            ok=True,
            text='<input type="hidden" name="csrf-token" value="tok-123"/>',
        )
        session.post.return_value = mock.Mock(status_code=303)
        with mock.patch("integrations.suwayomi.requests.Session", return_value=session):
            got = suwayomi._simple_login_session()
        self.assertIs(got, session)
        session.post.assert_called_once_with(
            "http://suwayomi:4567/login.html",
            data={"user": "reader", "pass": "pw", "csrf-token": "tok-123"},
            allow_redirects=False,
            timeout=suwayomi.TIMEOUT,
        )
