"""Share cards for music commentary: adapt a take or a note to the card renderer."""

from io import BytesIO
from types import SimpleNamespace

import requests
from PIL import Image, UnidentifiedImageError

from app import share_card
from listens import covers
from listens.models import Release
from listens.reactions import REACTIONS


def release_cover(release):
    """Return the album cover as an image, from its stored URL or Navidrome."""
    if release is None:
        return None
    if release.cover_url:
        return share_card._fetch_cover(release.cover_url)
    try:
        found = covers.navidrome_image(release)
        return Image.open(BytesIO(found[0])).convert("RGB") if found else None
    except (requests.RequestException, ValueError, UnidentifiedImageError):
        return None


def _media(title, meta, notes, score, when):
    """Return an object shaped like a tracked item, which the renderer reads."""
    item = SimpleNamespace(
        title=title,
        image="",
        release_year=None,
        media_type="music",
        season_number=None,
        episode_number=None,
        meta=[m for m in meta if m],
    )
    return SimpleNamespace(
        item=item, notes=notes, score=score, status="", end_date=when, start_date=None
    )


def take_card(take):
    """Return (media, cover) for one take on an artist, album or song."""
    subject = take.subject
    if take.artist_id:
        title, extra = take.artist.name, ""
        cover = (
            Release.objects.filter(artists=take.artist_id)
            .order_by("-cover_url", "pk")
            .first()
        )
    elif take.release_id:
        title, extra, cover = take.release.title, "", take.release
    else:
        title, extra = take.track.title, take.track.artist_text
        cover = take.track.release
    meta = [take.kind.title(), extra, "Loved" if take.loved else ""]
    media = _media(title or str(subject), meta, take.text, take.rating, take.updated_at)
    return media, release_cover(cover)


def note_card(note):
    """Return (media, cover) for one reaction or note on a song."""
    track = note.track
    meta = ["Song comment", track.artist_text, dict(REACTIONS).get(note.reaction, "")]
    media = _media(track.title, meta, note.text, None, note.created_at)
    return media, release_cover(track.release)
