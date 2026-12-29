"""Pictures for Wrapped: what is on this machine first, MusicBrainz only on a miss."""

import hashlib
import io
import tempfile
import time
from pathlib import Path

import requests
from django.conf import settings
from PIL import Image

from app import share_card, wrapped
from catalog.models import Work
from listens import covers
from listens.models import Release

CACHE = Path(tempfile.gettempdir()) / "ml-wrapped-art"
PAUSE = 1.1  # MusicBrainz allows about one request per second
THUMB = 600


def _open(data):
    try:
        picture = Image.open(io.BytesIO(data)).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    picture.thumbnail((THUMB, THUMB))
    return picture


def _keep(path, picture):
    CACHE.mkdir(mode=0o700, exist_ok=True)
    picture.save(path, "JPEG", quality=90)


class Art:
    """Resolve a row's art reference to a PIL picture, or None for a letter tile."""

    def __init__(self, user, budget=20, get=requests.get):
        """Init."""
        self.user, self.budget, self.get = user, budget, get
        self.memo = {}

    def __call__(self, ref):
        """Return the picture for ("release"|"artist"|"work", id, ...)."""
        if not ref:
            return None
        ref = tuple(ref)
        if ref not in self.memo:
            self.memo[ref] = getattr(self, "_" + ref[0])(*ref[1:])
        return self.memo[ref]

    def _url(self, url):
        """Read a file on this disk, then the cache, then the web."""
        url = str(url or "")
        if not url:
            return None
        root = str(getattr(settings, "MEDIA_URL", "") or "")
        folder = getattr(settings, "MEDIA_ROOT", "")
        if root and folder and url.startswith(root):
            base = Path(folder).resolve()
            path = (base / url[len(root) :]).resolve()
            if path.is_file() and path.is_relative_to(base):
                return _open(path.read_bytes())
        cached = CACHE / hashlib.sha256(url.encode()).hexdigest()
        if cached.is_file():
            return _open(cached.read_bytes())  # empty means it failed before
        picture = share_card._fetch_cover(url)
        if picture is None:
            CACHE.mkdir(mode=0o700, exist_ok=True)
            cached.touch()
        else:
            picture.thumbnail((THUMB, THUMB))
            _keep(cached, picture)
        return picture

    def _navidrome(self, release):
        if not covers.configured():
            return None
        try:
            found = covers.navidrome_image(release)
        except (requests.RequestException, ValueError):
            return None
        return _open(found[0]) if found else None

    def _release(self, pk):
        release = Release.objects.filter(pk=pk, user=self.user).first()
        if release is None:
            return None
        covers.borrow(release)
        cached = CACHE / f"release-{self.user.pk}-{release.pk}"
        if cached.is_file():
            return _open(cached.read_bytes())
        picture = self._navidrome(release) or self._url(release.cover_url)
        if picture is None and not release.cover_tried and self.budget > 0:
            self.budget -= 1
            try:
                url = covers.archive_url(release, self.get)
            except (requests.RequestException, ValueError):
                return None
            release.cover_url = url or release.cover_url
            release.cover_tried = True
            release.save(update_fields=["cover_url", "cover_tried", "mbid"])
            picture = self._url(url)
            time.sleep(PAUSE if self.get is requests.get else 0)
        if picture is not None:
            _keep(cached, picture)
        return picture

    def _artist(self, name, *albums):
        artist = wrapped.artist_row(self.user, name)
        picture = self._url(artist.image_url) if artist else None
        for album in albums:
            picture = picture or self._release(album)
        return picture

    def _work(self, pk):
        work = Work.objects.select_related("item").filter(pk=pk).first()
        if work is None:
            return None
        cover = work.cover
        item = work.item if work.item_id else None
        urls = (
            getattr(item, "custom_image", ""),
            cover() if callable(cover) else cover,
        )
        for url in urls:
            picture = self._url(url)
            if picture is not None:
                return picture
        return None
