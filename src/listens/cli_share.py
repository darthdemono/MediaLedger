"""ml card and ml story: the share pages from the command line.

The same views as the browser run, so both ends take the same choices.
"""

from pathlib import Path

from django.contrib.messages import get_messages
from django.contrib.messages.storage.cookie import CookieStorage
from django.http import Http404
from django.test import RequestFactory

from integrations import provider_keys
from ledger import plans
from listens import lyrics, pages_lyrics
from listens.models import Track


def _fail(message, code=10):
    raise plans.PlanError(message, code)


def _track(user, wanted):
    """Find a song by id or exact title."""
    mine = Track.objects.filter(user=user)
    found = (
        mine.filter(pk=wanted)
        if wanted.isdigit()
        else mine.filter(title__iexact=wanted)
    )
    found = list(found[:5])
    if not found:
        _fail("Song not found", 3)
    if len(found) > 1:
        _fail("Several songs: give the id, one of " + str([t.pk for t in found]))
    return found[0]


def _line_at(track, text):
    """Return the index of the timed line being sung at m:ss."""
    at = pages_lyrics._seconds_in(text)
    if at is None:
        _fail("Write --from as 1:02 or as seconds")
    before = [i for i, (when, _) in enumerate(lyrics.timed(track)) if when < at + 1]
    return before[-1] if before else 0


def run(user, action, o):
    """Make the file and return what was written."""
    provider_keys.apply()  # keys saved in the app, as a web request has them
    track = _track(user, o["track"] or "")
    params = {
        "mode": "commentary" if o["commentary"] else "lyrics",
        "detail": o["detail"],
        "line": o["line"],
        "font": o["font"],
    }
    if action == "card":
        view, out = pages_lyrics.lyrics_card, o["out"] or f"{track.pk}.png"
    else:
        view, out = pages_lyrics.lyrics_video, o["out"] or f"{track.pk}.mp4"
        params |= {"seconds": o["seconds"], "sound": o["sound"]}
        if o["line"] or not lyrics.timed(track):
            params |= {"kind": "still", "at": o["start"]}
        else:
            params["start"] = _line_at(track, o["start"])
    request = RequestFactory().get("/", params)
    request.user = user
    request._messages = CookieStorage(request)
    try:
        reply = view(request, username=user.username, pk=track.pk)
    except Http404:
        _fail("Connect Navidrome first", 3)
    if reply.status_code != 200:  # noqa: PLR2004
        said = [str(m) for m in get_messages(request)]
        _fail(said[0] if said else "Nothing to make from these choices")
    Path(out).write_bytes(reply.content)
    return {"file": str(out), "bytes": len(reply.content), "track": track.pk}
