"""Reading progress sync from Komga (covers web reader, OPDS, and Kobo Sync)."""

import logging

import requests
from django.conf import settings
from django.contrib.auth import get_user_model

from app.mixins import disable_fetch_releases
from app.models import Book, Comic, Item, Manga, MediaTypes, Sources, Status

logger = logging.getLogger(__name__)

TIMEOUT = 20
PAGE = 200
MAX_PAGES = 50


def _headers():
    return {"X-API-Key": settings.KOMGA_API_KEY}


def _komga_base():
    return (settings.KOMGA_URL or "").rstrip("/")


def _configured():
    return bool(_komga_base() and settings.KOMGA_API_KEY)


def _library_types(get=requests.get):
    """Map Komga library id -> (MediaTypes value, Django model class)."""
    reply = get(
        f"{_komga_base()}/api/v1/libraries", headers=_headers(), timeout=TIMEOUT
    )
    reply.raise_for_status()
    mapping = {}
    for lib in reply.json() or []:
        name = str(lib.get("name") or "").lower()
        if "manga" in name:
            mapping[lib.get("id")] = (MediaTypes.MANGA.value, Manga)
        elif "comic" in name:
            mapping[lib.get("id")] = (MediaTypes.COMIC.value, Comic)
        else:
            mapping[lib.get("id")] = (MediaTypes.BOOK.value, Book)
    return mapping


def _series(post=requests.post):
    """Return every series from Komga with read counts."""
    out = []
    for page in range(MAX_PAGES):
        reply = post(
            f"{_komga_base()}/api/v1/series/list",
            params={"page": page, "size": PAGE},
            json={},
            headers=_headers(),
            timeout=TIMEOUT,
        )
        reply.raise_for_status()
        body = reply.json() or {}
        rows = body.get("content") or []
        out.extend(rows)
        if not rows or body.get("last", True):
            break
    return out


def _ensure_entry(user, row, media_type, model):
    title = str((row.get("metadata") or {}).get("title") or row.get("name") or "")
    title = title.strip()[:255]
    if not title:
        return None, False
    existing = (
        model.objects.filter(user=user, item__title__iexact=title).first()
        or model.objects.filter(user=user, item__media_id=f"komga-{row['id']}").first()
        or model.objects.filter(user=user, item__media_id=f"komga:{row['id']}").first()
    )
    if existing is not None:
        return existing, False
    item, _ = Item.objects.get_or_create(
        media_id=f"komga-{row['id']}",
        source=Sources.MANUAL.value,
        media_type=media_type,
        defaults={"title": title, "image": settings.IMG_NONE},
    )
    entry = model.objects.create(
        user=user, item=item, status=Status.PLANNING.value, progress=0
    )
    return entry, True


def _sync_row(owner, row, lib_types, counts):
    read_count = int(row.get("booksReadCount") or 0)
    in_progress = int(row.get("booksInProgressCount") or 0)
    total = int(row.get("booksCount") or 0)
    if read_count <= 0 and in_progress <= 0:
        return
    media_type, model = lib_types.get(
        row.get("libraryId"), (MediaTypes.COMIC.value, Comic)
    )
    entry, created = _ensure_entry(owner, row, media_type, model)
    if entry is None:
        return
    if created:
        counts["created"] += 1
    changed = False
    if read_count > entry.progress:
        entry.progress = read_count
        changed = True
    if total > 0 and read_count >= total and entry.status != Status.COMPLETED.value:
        entry.status = Status.COMPLETED.value
        changed = True
    elif (
        (read_count > 0 or in_progress > 0)
        and entry.status == Status.PLANNING.value
    ):
        entry.status = Status.IN_PROGRESS.value
        changed = True
    if changed:
        entry.save(update_fields=["progress", "status"])
        counts["updated"] += 1


def sync(user=None, get=requests.get, post=requests.post):
    """Pull Komga reading progress (including Kobo Sync) into MediaLedger."""
    counts = {"created": 0, "updated": 0}
    if not _configured():
        return counts
    owner = user or get_user_model().objects.order_by("id").first()
    if owner is None:
        return counts
    lib_types = _library_types(get=get)
    rows = _series(post=post)
    with disable_fetch_releases():
        for row in rows:
            _sync_row(owner, row, lib_types, counts)
    return counts
