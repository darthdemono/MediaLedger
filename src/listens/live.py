"""Everything playing right now, from every source, as one list.

Sources: players that push ListenBrainz playing_now (Lumae and scrobblers), Navidrome's
now playing list (Feishin, Symfonium and every other Subsonic player) and Jellyfin
sessions (episodes, films, music). A few seconds of cache keeps polling cheap.
"""

import json
import re
import time

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from catalog.normalize import fold_text
from listens import covers, entities, games_live, live_sources, lyrics, now
from listens.ingest import name_key
from listens.models import Track

TTL = 3
ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
VIDEO_KINDS = ("movie", "episode", "anime", "video")
_cache = {"at": 0.0, "nav": [], "jf": []}
_first_seen = {}  # (server user, player, song) -> monotonic time first seen
_pos_seen = {}  # (server user, player, song) -> (raw_elapsed, monotonic_at)


def _pushed(user):
    """Items from players that submit playing_now or playback heartbeats."""
    items = []
    for row in now.active(user):
        if row.client == "game":
            items.append(games_live.item(row, user))
            continue
        if row.client == "manga":
            items.append(
                {
                    "kind": "manga",
                    "title": row.track,
                    "sub": row.release,
                    "artist": "",
                    "album": "",
                    "source": row.source.title() or "Suwayomi",
                    "via": "",
                    "elapsed": max(
                        0, int((timezone.now() - row.started_at).total_seconds())
                    ),
                    "total": None,
                    "playing": True,
                    "owner": "",
                    "art": row.artist,
                    "track_id": None,
                    "key": fold_text(f"manga {row.track}"),
                }
            )
            continue
        if row.client in VIDEO_KINDS:
            elapsed, total, _ = now.progress(row)
            items.append(
                {
                    "kind": row.client,
                    "title": row.track,
                    "sub": row.release,
                    "artist": "",
                    "album": "",
                    "source": row.source.removeprefix("video:") or "Player",
                    "via": "",
                    "elapsed": elapsed,
                    "total": total,
                    "playing": True,
                    "owner": "",
                    "art": row.artist,
                    "track_id": None,
                    "key": fold_text(f"{row.client} {row.track}"),
                }
            )
            continue
        track = entities.find(Track, user, name_key(row.artist, row.track))
        cover = track.release_id if track else None
        items.append(
            {
                "kind": "music",
                "title": row.track,
                "sub": " - ".join(x for x in (row.artist, row.release) if x),
                "artist": row.artist,
                "album": row.release,
                "source": row.source or "Scrobbler",
                "via": "",
                "elapsed": now.progress(row)[0],
                "total": now.progress(row)[1],
                "playing": True,
                "owner": "",
                "art": f"/ml/now/art/cover/{cover}" if cover else "",
                "track_id": track.pk if track else None,
                "key": fold_text(f"{row.artist} {row.track}"),
            }
        )
    return items


def parse_map(text):
    """Turn "server_name:ml_name,..." into {folded server name: folded ml name}."""
    pairs = (p.split(":", 1) for p in (text or "").split(",") if ":" in p)
    return {fold_text(a): fold_text(b) for a, b in pairs if a.strip() and b.strip()}


def mine(user, owner, mapping):
    """Return True when a server user (owner) is this MediaLedger user.

    With no mapping, a lone MediaLedger account owns everything; with several
    accounts an unmapped player belongs to nobody, so nobody sees another's music.
    """
    if mapping:
        return mapping.get(fold_text(owner)) == fold_text(user.username)
    return get_user_model().objects.count() == 1


def clock(seconds):
    """Return seconds as m:ss, or h:mm:ss for long items."""
    minutes, sec = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{sec:02d}" if hours else f"{minutes}:{sec:02d}"


def _navidrome_elapsed(item):
    """Estimate how far into a Navidrome track a player is.

    Navidrome only says when the play started in whole minutes, so remember when
    this player was first seen on this song and take the larger of the two.
    """
    now_s = time.monotonic()
    ident = (item["owner"], item["source"], item["key"])
    first = _first_seen.setdefault(ident, now_s - item.get("ago", 0))
    return max(now_s - first, item.get("ago", 0))


def finish(item):
    """Add elapsed, percent, remaining and a m:ss label to an item copy."""
    item = dict(item)
    if item.get("kind") == "music" and covers.configured():
        item["lyrics"] = lyrics.synced(
            item.get("artist") or "", item["title"], item.get("song_id")
        )
        item["lyrics_json"] = json.dumps(item["lyrics"])
    total = item.get("total")
    if item["via"] == "Navidrome" and item.get("elapsed") is None:
        elapsed = _navidrome_elapsed(item)  # an older server that sends no position
    elif item["via"] == "Navidrome" and item.get("elapsed") is not None:
        # Advance smoothly while Navidrome repeats the same client heartbeat position.
        now_s = time.monotonic()
        ident = (item.get("owner"), item.get("source"), item.get("key"))
        raw = item["elapsed"]
        if None in ident:
            elapsed = raw
        else:
            prev = _pos_seen.get(ident)
            if prev is None or prev[0] != raw or not item.get("playing"):
                _pos_seen[ident] = (raw, now_s)
                elapsed = raw
            else:
                elapsed = raw + (now_s - prev[1]) * item.get("rate", 1)
    elif item["via"]:
        # The position was read when the cache filled; a playing source moved on.
        drift = time.monotonic() - _cache["at"] if item.get("playing") else 0
        elapsed = (item.get("elapsed") or 0) + drift * item.get("rate", 1)
    else:
        elapsed = item.get("elapsed") or 0
    item["position"] = round(min(elapsed, total) if total else elapsed, 2)
    if total:
        elapsed = min(elapsed, total)
        item["percent"] = round(100 * elapsed / total, 1)
        item["left"] = round(total - elapsed)
        item["label"] = f"{clock(elapsed)} / {clock(total)}"
    elif elapsed:
        item["label"] = clock(elapsed)
    return item


def _same_song(a, b):
    """Tell if two items name one song, however each player spells the artists."""
    if fold_text(a["title"]) != fold_text(b["title"]):
        return False
    first, second = fold_text(a["artist"]), fold_text(b["artist"])
    return first in second or second in first


def _without_echoes(pushed, nav):
    """Drop the scrobbles Navidrome sends for players its own list already shows."""
    return [
        p
        for p in pushed
        if not (nav and p["source"].casefold() == "navidrome")
        and not any(_same_song(p, n) for n in nav)
    ]


def _link_tracks(user, found):
    """Give Navidrome items the song page of the track you know."""
    for item in found:
        track = entities.find(Track, user, name_key(item["artist"], item["title"]))
        if track:
            item["track_id"] = track.pk


def items(user):
    """Return everything playing now for this user. Remote lookups are cached."""
    if time.monotonic() - _cache["at"] > TTL:
        _cache["nav"] = live_sources.navidrome_items()
        _cache["jf"] = live_sources.jellyfin_items()
        _cache["steam"] = live_sources.steam_items()
        _cache["kg"] = live_sources.komga_items()
        _cache["at"] = time.monotonic()
        live_now = {(i["owner"], i["source"], i["key"]) for i in _cache["nav"]}
        for gone in set(_first_seen) - live_now:
            del _first_seen[gone]
        for gone in set(_pos_seen) - live_now:
            del _pos_seen[gone]
    nav = [
        i
        for i in _cache["nav"]
        if mine(user, i["owner"], parse_map(settings.ML_NAVIDROME_USERS))
    ]
    jf = [
        i
        for i in _cache["jf"]
        if mine(user, i["owner"], parse_map(settings.ML_JELLYFIN_USERS))
    ]
    steam = [
        i
        for i in _cache.get("steam", [])
        if mine(user, i["owner"], parse_map(settings.ML_STEAM_USERS))
    ]
    kg = _cache.get("kg", [])
    nav = [dict(i) for i in nav]
    _link_tracks(user, nav)
    pushed = _without_echoes(_pushed(user), nav)
    # Whatever is actually playing comes before paused players.
    ordered = sorted(
        [*nav, *pushed, *jf, *steam, *kg], key=lambda i: not i.get("playing")
    )
    return [finish(i) for i in ordered]


def art(kind, ident):
    """Fetch poster bytes for the proxy: (bytes, content_type) or None."""
    if not ID.fullmatch(ident or ""):
        return None
    try:
        if kind == "nd" and covers.configured():
            reply = covers.subsonic("getCoverArt", id=ident, size=400)
        elif kind == "jf" and settings.JELLYFIN_URL and settings.JELLYFIN_NOW_KEY:
            reply = requests.get(
                f"{settings.JELLYFIN_URL.rstrip('/')}/Items/{ident}/Images/Primary",
                params={"maxWidth": 400},
                headers=live_sources.jellyfin_headers(),
                timeout=live_sources.TIMEOUT,
            )
        elif (
            kind == "kg"
            and getattr(settings, "KOMGA_URL", "")
            and getattr(settings, "KOMGA_API_KEY", "")
        ):
            reply = requests.get(
                f"{settings.KOMGA_URL.rstrip('/')}/api/v1/books/{ident}/thumbnail",
                headers={"X-API-Key": settings.KOMGA_API_KEY},
                timeout=live_sources.TIMEOUT,
            )
        else:
            return None
    except requests.RequestException:
        return None
    ctype = reply.headers.get("Content-Type", "")
    if reply.status_code != covers.OK or "image" not in ctype:
        return None
    return reply.content, ctype
