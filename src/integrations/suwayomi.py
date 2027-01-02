"""Two-way reading progress sync with Suwayomi-Server via its GraphQL API."""

import logging
import re
from datetime import UTC, datetime, timedelta

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from app.mixins import disable_fetch_releases
from app.models import Item, Manga, MediaTypes, Sources, Status
from listens.models import NowPlaying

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


_CSRF_RE = re.compile(r'name="csrf-token"\s+value="([^"]+)"')


def _simple_login_session():
    """Return an authenticated Session when Suwayomi uses SIMPLE_LOGIN, else None."""
    user = getattr(settings, "SUWAYOMI_USERNAME", "")
    pw = getattr(settings, "SUWAYOMI_PASSWORD", "")
    base = (settings.SUWAYOMI_URL or "").rstrip("/")
    if not (user and pw and base):
        return None
    session = requests.Session()
    try:
        page = session.get(f"{base}/login.html", timeout=TIMEOUT)
    except requests.RequestException:
        return None
    match = _CSRF_RE.search(page.text or "") if page.ok else None
    if not match:
        return None
    try:
        reply = session.post(
            f"{base}/login.html",
            data={"user": user, "pass": pw, "csrf-token": match.group(1)},
            allow_redirects=False,
            timeout=TIMEOUT,
        )
    except requests.RequestException:
        return None
    if reply.status_code in (302, 303) and session.cookies:
        return session
    return None


def _login(post=requests.post):
    """Return a Bearer token when Suwayomi uses UI_LOGIN, else None."""
    user = getattr(settings, "SUWAYOMI_USERNAME", "")
    pw = getattr(settings, "SUWAYOMI_PASSWORD", "")
    url = _endpoint()
    if not (user and pw and url):
        return None
    query = (
        "mutation($u: String!, $p: String!) { "
        "login(input: { username: $u, password: $p }) { accessToken } }"
    )
    reply = post(
        url,
        json={"query": query, "variables": {"u": user, "p": pw}},
        timeout=TIMEOUT,
    )
    if not reply.ok:
        return None
    data = (reply.json() or {}).get("data") or {}
    return (data.get("login") or {}).get("accessToken")


def _gql(query, variables=None, post=requests.post, token=None):
    url = _endpoint()
    if not url:
        return None
    kwargs = {
        "json": {"query": query, "variables": variables or {}},
        "auth": None if token else _auth(),
        "timeout": TIMEOUT,
    }
    if token:
        kwargs["headers"] = {"Authorization": f"Bearer {token}"}
    reply = post(url, **kwargs)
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
            user=user, item__media_id=f"suwayomi-{suwayomi_id}"
        ).first()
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
        media_id=f"suwayomi-{node['id']}",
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


def _update_reading_now(owner, nodes):
    """Push the most recently read Suwayomi chapter (within 20m) to NowPlaying."""
    newest = None
    for node in nodes:
        title = str(node.get("title") or "").strip()[:300]
        for ch in (node.get("chapters") or {}).get("nodes") or []:
            try:
                stamp = int(ch.get("lastReadAt") or 0)
            except (TypeError, ValueError):
                continue
            if stamp > 10_000_000_000:  # noqa: PLR2004 - ms -> s
                stamp //= 1000
            if stamp > 0 and (newest is None or stamp > newest[0]):
                newest = (stamp, title, ch)
    if newest is None:
        return
    stamp, title, ch = newest
    when = datetime.fromtimestamp(stamp, tz=UTC)
    if timezone.now() - when > timedelta(minutes=20):
        return
    ch_name = ch.get("name") or f"Chapter {ch.get('chapterNumber')}"
    page = ch.get("lastPageRead") or 0
    details = f"{ch_name} (p. {page + 1})" if page else str(ch_name)
    NowPlaying.objects.update_or_create(
        user=owner,
        source="suwayomi",
        defaults={
            "artist": "",
            "track": title,
            "release": details[:500],
            "track_ms": None,
            "client": "manga",
            "started_at": when,
        },
    )


def _sync_node(owner, node, counts, post, token=None):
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
            _gql(
                MARK_CHAPTER_MUTATION,
                variables={"id": ch["id"]},
                post=post,
                token=token,
            )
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
    session = None
    token = None
    if post is requests.post:
        session = _simple_login_session()
        if session is not None:
            post = session.post
        else:
            token = _login(post=post)
    try:
        data = _gql(LIBRARY_QUERY, post=post, token=token)
        if not data:
            return counts
        nodes = (data.get("mangas") or {}).get("nodes") or []
        with disable_fetch_releases():
            for node in nodes:
                _sync_node(owner, node, counts, post, token=token)
            _update_reading_now(owner, nodes)
    finally:
        if session is not None:
            session.close()
    return counts
