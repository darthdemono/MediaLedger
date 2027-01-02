"""Pictures for Wrapped: what is on this machine first, MusicBrainz only on a miss."""

import hashlib
import io
import logging
import os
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

# one folder per account: a command run as root must not lock the web server out
CACHE = Path(tempfile.gettempdir()) / f"ml-wrapped-art-{os.getuid()}"
PAUSE = 1.1  # MusicBrainz allows about one request per second
THUMB = 600
logger = logging.getLogger(__name__)


def _open(data):
    try:
        picture = Image.open(io.BytesIO(data)).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    picture.thumbnail((THUMB, THUMB))
    return picture


def _keep(path, picture=None):
    """Cache a picture, or an empty mark for a failure; a cache must never break."""
    try:
        CACHE.mkdir(mode=0o700, exist_ok=True)
        if picture is None:
            path.touch()
        else:
            picture.save(path, "JPEG", quality=90)
    except OSError:
        logger.warning("Wrapped: cannot write the artwork cache")


def key(ref):
    """Name one picture: "release:12", "artist:Muse", "work:5"."""
    return f"{ref[0]}:{ref[1]}"


def _own(user, name):
    """Return where this user's own picture for a name is kept (next to the db)."""
    folder = getattr(settings, "WRAPPED_PICTURES", None) or (
        Path(settings.BASE_DIR) / "db" / "wrapped_pictures"
    )
    base = Path(folder).resolve()
    digest = hashlib.sha256(name.encode()).hexdigest()
    target = (base / str(int(user.pk)) / digest).resolve()
    if not target.is_relative_to(base):
        msg = "invalid picture path"
        raise wrapped.BadWrappedError(msg)
    return target


def chosen(user, name):
    """Return (whether the user decided, their picture or None for "no picture")."""
    path = _own(user, name)
    if not path.is_file():
        return False, None
    data = path.read_bytes()
    return True, _open(data) if data else None


def choose(user, name, data):
    """Keep bytes as the picture, b"" for none, or None to go back to automatic."""
    path = _own(user, name)
    if data is None:
        path.unlink(missing_ok=True)
        return
    if data:
        picture = _open(data)
        if picture is None:
            msg = "that file is not a picture"
            raise wrapped.BadWrappedError(msg)
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=90)
        data = out.getvalue()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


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
            own, picture = chosen(self.user, key(ref))
            self.memo[ref] = picture if own else getattr(self, "_" + ref[0])(*ref[1:])
        return self.memo[ref]

    def lead(self):
        """Return the big top picture the user decided on, as chosen() does."""
        return chosen(self.user, "lead")

    def _url(self, url):
        """Read a file on this disk, then the cache, then the web."""
        url = str(url or "")
        if not url:
            return None
        root = str(getattr(settings, "MEDIA_URL", "") or "")
        folder = getattr(settings, "MEDIA_ROOT", "")
        if root and folder and url.startswith(root):
            base_dir = os.path.realpath(folder)
            rel = url[len(root) :].lstrip("/")
            if "\\" in rel or ".." in rel.split("/"):
                return None
            fullpath = os.path.realpath(os.path.join(base_dir, rel))  # noqa: PTH118
            if not fullpath.startswith(base_dir + os.sep):
                return None
            if os.path.isfile(fullpath):  # noqa: PTH113
                with open(fullpath, "rb") as handle:  # noqa: PTH123
                    return _open(handle.read())
        cached = CACHE / hashlib.sha256(url.encode()).hexdigest()
        if cached.is_file():
            return _open(cached.read_bytes())  # empty means it failed before
        picture = share_card._fetch_cover(url)
        if picture is None:
            _keep(cached)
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
            picture = picture or self(("release", album))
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
