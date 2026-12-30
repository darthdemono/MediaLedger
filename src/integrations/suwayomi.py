"""Two-way reading progress sync with Suwayomi-Server via its GraphQL API."""

import logging

import requests
from django.conf import settings
from django.contrib.auth import get_user_model

from app.mixins import disable_fetch_releases
from app.models import Item, Manga, MediaTypes, Sources, Status

logger = logging.getLogger(__name__)

TIMEOUT = 20
LIBRARY_QUERY = """
query LibraryMangas {
  mangas(condition: { inLibrary: true }) {
    nodes {
      id
      title
      thumbnailUrl
      chapters {
        nodes {
          id
          name
          chapterNumber
          isRead
          lastPageRead
          lastReadAt
        }
      }
    }
  }
}
"""
MARK_CHAPTER_MUTATION = """
mutation MarkChapterRead($id: Int!) {
  updateChapter(input: { id: $id, patch: { isRead: true } }) {
    chapter {
      id
      isRead
    }
  }
}
"""


def _endpoint():
    base = (settings.SUWAYOMI_URL or "").rstrip("/")
    return f"{base}/api/graphql" if base else ""


def _auth():
    user = getattr(settings, "SUWAYOMI_USERNAME", "")
    pw = getattr(settings, "SUWAYOMI_PASSWORD", "")
    return (user, pw) if user and pw else None


def _gql(query, variables=None, post=requests.post):
    url = _endpoint()
    if not url:
        return None
    reply = post(
        url,
        json={"query": query, "variables": variables or {}},
        auth=_auth(),
        timeout=TIMEOUT,
    )
    reply.raise_for_status()
    payload = reply.json()
    if payload.get("errors"):
        logger.warning("Suwayomi GraphQL errors: %s", payload["errors"])
    return payload.get("data") or {}


def _target_user(user=None):
    if user is not None:
        return user
    return get_user_model().objects.order_by("id").first()


def _match_manga(user, title, suwayomi_id):
    return (
        Manga.objects.filter(user=user, item__title__iexact=title).first()
        or Manga.objects.filter(
            user=user, item__media_id=f"suwayomi:{suwayomi_id}"
        ).first()
    )


def _ensure_manga(user, node):
    title = str(node.get("title") or "").strip()[:255]
    if not title:
        return None, False
    existing = _match_manga(user, title, node.get("id"))
    if existing is not None:
        return existing, False
    item, _ = Item.objects.get_or_create(
        media_id=f"suwayomi:{node['id']}",
        source=Sources.MANUAL.value,
        media_type=MediaTypes.MANGA.value,
        defaults={
            "title": title,
            "image": settings.IMG_NONE,
        },
    )
    manga = Manga.objects.create(
        user=user, item=item, status=Status.PLANNING.value, progress=0
    )
    return manga, True


def _sorted_chapters(node):
    chapters = (node.get("chapters") or {}).get("nodes") or []
    return sorted(
        chapters,
        key=lambda c: (
            c.get("chapterNumber") if c.get("chapterNumber") is not None else 0,
            c.get("id") or 0,
        ),
    )


def _sync_node(owner, node, counts, post):
    manga, created = _ensure_manga(owner, node)
    if manga is None:
        return
    if created:
        counts["created"] += 1
    chapters = _sorted_chapters(node)
    remote_read = sum(1 for c in chapters if c.get("isRead"))
    if remote_read > manga.progress:
        manga.progress = remote_read
        if chapters and remote_read >= len(chapters):
            manga.status = Status.COMPLETED.value
        elif manga.status == Status.PLANNING.value:
            manga.status = Status.IN_PROGRESS.value
        manga.save(update_fields=["progress", "status"])
        counts["pulled"] += 1
    elif manga.progress > remote_read and chapters:
        to_mark = [c for c in chapters[: manga.progress] if not c.get("isRead")]
        for ch in to_mark:
            _gql(MARK_CHAPTER_MUTATION, variables={"id": ch["id"]}, post=post)
            counts["chapters_marked"] += 1
        if to_mark:
            counts["pushed"] += 1


def sync(user=None, post=requests.post):
    """Run a two-way progress sync between MediaLedger and Suwayomi-Server.

    Higher progress wins in both directions so neither side wipes read history.
    """
    counts = {"pulled": 0, "created": 0, "pushed": 0, "chapters_marked": 0}
    if not _endpoint():
        return counts
    owner = _target_user(user)
    if owner is None:
        return counts
    data = _gql(LIBRARY_QUERY, post=post)
    if not data:
        return counts
    with disable_fetch_releases():
        for node in (data.get("mangas") or {}).get("nodes") or []:
            _sync_node(owner, node, counts, post)
    return counts
