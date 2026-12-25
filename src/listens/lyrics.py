"""Lyrics from Navidrome: timed lines for Playing now and the 9:16 share card."""

import hashlib
import re

import requests
from django.core.cache import cache

from listens import covers, share
from listens.models import Note, Take

MAX_PICK = 5
MAX_LINE = 200
CACHE_SECONDS = 3600
# Far more than the card can show; the renderer sizes and trims what fits.
MAX_COMMENT = 2500
LRC_TAG = re.compile(r"^(\s*\[[^\]]*\])+")


class UnreachableError(Exception):
    """Navidrome did not answer usefully."""


def _call(path, **params):
    """Return the subsonic-response body; {} when the server refuses the call."""
    try:
        reply = covers.subsonic(path, **params)
        if reply.status_code == requests.codes.not_found:  # endpoint unknown
            return {}
        reply.raise_for_status()
        body = reply.json()["subsonic-response"]
        return body if body.get("status", "ok") == "ok" else {}
    except (requests.RequestException, ValueError, KeyError, AttributeError):
        # "from None": the request URL carries the password.
        raise UnreachableError from None


def _find(name, names):
    """Find the Navidrome song with this title by one of these artists."""
    found = _call("search3", query=name, songCount=20).get("searchResult3")
    title = name.casefold()
    for song in (found or {}).get("song") or []:
        # each artist on its own too: joiners differ ("with", a bullet, "feat.")
        credited = [
            song.get("artist"),
            *(a.get("name") for a in song.get("artists") or []),
        ]
        who = [w.casefold() for w in credited if w]
        if (song.get("title") or "").casefold() == title and (
            not names or any(n in w or w in n for n in names for w in who)
        ):
            return song.get("id")
    return None


def _clean(values):
    """Return non-empty lyric lines without LRC time tags."""
    out = (LRC_TAG.sub("", str(v)).strip()[:MAX_LINE] for v in values)
    return [v for v in out if v]


def fetch(track):
    """Return the song's lyric lines, [] when there are none."""
    artists = [a.name for a in track.artists.all()] or [track.artist_text]
    names = [n.casefold() for n in artists if n]
    song_id = _find(track.title, names)
    if song_id:
        found = _call("getLyricsBySongId", id=song_id).get("lyricsList") or {}
        sets = found.get("structuredLyrics") or []
        # Synced first: it is the one split into sung lines.
        for entry in sorted(sets, key=lambda s: not s.get("synced")):
            lines = _clean(row.get("value", "") for row in entry.get("line") or [])
            if lines:
                return lines
    plain = _call("getLyrics", artist=artists[0] or "", title=track.title)
    return _clean(str((plain.get("lyrics") or {}).get("value") or "").splitlines())


def synced(artist, title, song_id=None):
    """Return [[seconds, line]] for a playing song, [] without timed lyrics."""
    key = "ml-lrc-" + hashlib.sha256(f"{song_id}|{artist}|{title}".encode()).hexdigest()
    found = cache.get(key)
    if found is not None:
        return found
    try:
        ident = song_id or _find(title, [artist.casefold()] if artist else [])
        sets = []
        if ident:
            body = _call("getLyricsBySongId", id=ident).get("lyricsList") or {}
            sets = body.get("structuredLyrics") or []
    except UnreachableError:
        return []  # not cached: ask again on the next refresh
    found = []
    for entry in sets:
        if entry.get("synced"):
            offset = entry.get("offset") or 0
            found = [
                [
                    round(max(0, row["start"] - offset) / 1000, 2),
                    str(row.get("value", ""))[:MAX_LINE],
                ]
                for row in entry.get("line") or []
                if "start" in row
            ]
            break
    cache.set(key, found, CACHE_SECONDS)
    return found


def timed(track):
    """Return the song's timed lines, [] when it has none."""
    names = [a.name for a in track.artists.all()] or [track.artist_text]
    return synced(names[0] or "", track.title)


def audio(track):
    """Return the song file from Navidrome, or None when it cannot be had."""
    names = [a.name for a in track.artists.all()] or [track.artist_text]
    try:
        ident = _find(track.title, [n.casefold() for n in names if n])
        if not ident:
            return None
        reply = covers.subsonic("stream", id=ident, format="raw")
    except (UnreachableError, requests.RequestException):
        return None
    kind = reply.headers.get("Content-Type", "")
    # a refusal is a 200 too, sent as JSON
    if reply.status_code != requests.codes.ok or "json" in kind or "xml" in kind:
        return None
    return reply.content


# how composer names come joined in one string
SEVERAL = re.compile(chr(0x2022) + "|;| / ")
DETAILS = {"artists": "Artists", "composer": "Composer", "file": "File details"}


def details(track, wanted):
    """Return card rows about the song file, read from Navidrome and not stored."""
    if not wanted or not covers.configured():
        return []
    names = [a.name for a in track.artists.all()] or [track.artist_text]
    try:
        ident = _find(track.title, [n.casefold() for n in names if n])
        song = _call("getSong", id=ident).get("song") if ident else None
    except UnreachableError:
        return []
    if not song:
        return []
    rows = []
    if "artists" in wanted:
        who = [a.get("name") for a in song.get("artists") or []]
        who = ", ".join(filter(None, who)) or song.get("artist")
        rows.append(f"Artists: {who}" if who else "")
    if "composer" in wanted:
        who = [
            c["artist"]["name"]
            for c in song.get("contributors") or []
            if c.get("role") == "composer" and c.get("artist", {}).get("name")
        ] or [
            n.strip()
            for n in SEVERAL.split(song.get("displayComposer") or "")
            if n.strip()
        ]
        label = "Composers" if len(who) > 1 else "Composer"
        rows.append(f"{label}: {', '.join(who)}" if who else "")
    if "file" in wanted:
        rate = song.get("samplingRate")
        parts = [
            str(song.get("suffix") or "").upper(),
            f"{song['bitRate']} kbps" if song.get("bitRate") else "",
            f"{song['bitDepth']}-bit" if song.get("bitDepth") else "",
            f"{rate / 1000:g} kHz" if rate else "",
        ]
        rows.append(f" {chr(0xB7)} ".join(filter(None, parts)))
    return [row for row in rows if row]


def commentary(user, track, note=None):
    """Return your words on the song: the asked note, the take, else the newest note."""
    if note:
        found = Note.objects.filter(user=user, track=track, pk=note).first()
        if found and found.text:
            return found.text
    take = Take.objects.filter(user=user, track=track).exclude(text="").first()
    note = Note.objects.filter(user=user, track=track).exclude(text="")
    found = take or note.order_by("-created_at").first()
    return found.text if found else ""


def card(track, lines, comment=""):
    """Return (media, cover) for the picked lines, ready for the renderer."""
    if not lines and comment:  # your words alone take the main panel
        media = share._media(
            track.title, [track.artist_text], comment[:MAX_COMMENT], None, None
        )
        return media, share.release_cover(track.release)
    # "||" means a spoiler to the renderer; in a lyric it is only punctuation.
    text = "\n".join(line.replace("||", "| |") for line in lines)
    media = share._media(track.title, [track.artist_text], text, None, None)
    media.verbatim = True  # lyrics are not Markdown
    # your words get their own box, smaller than the lyrics
    media.aside = (
        share.share_card._plain(comment[:MAX_COMMENT], rich=True) if comment else ""
    )
    return media, share.release_cover(track.release)
