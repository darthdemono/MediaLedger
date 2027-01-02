"""Wrapped: pick a period and sections, get plain rows that every layout can draw.

A section is {"key", "title", "rows": [{"name", "sub", "value", "art", "move"}]}.
"""

import hashlib
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from itertools import pairwise

import requests
from django.apps import apps
from django.core.cache import cache
from django.utils import timezone

from catalog.models import Credit, FieldClaim, Kind, Work
from ledger import insight
from ledger.models import Experience
from ledger.templatetags.ledger_tags import rating_stars
from listens import covers, stats
from listens.entities import split_artists
from listens.models import Artist, Release, Track
from relations import map as tree_map

PERIODS = {
    "7d": "Last 7 days",
    "week": "This week",
    "30d": "Last 30 days",
    "month": "This month",
    "last_month": "Last month",
    "year": "This year",
    "last_year": "Last year",
    "all": "All time",
    "custom": "Custom",
}
MUSIC = {
    "top_artists": "Top artists",
    "top_albums": "Top albums",
    "top_songs": "Top songs",
    "top_genres": "Top genres",
    "totals": "In numbers",
    "clock": "Listening clock",
    "weekday": "Days of the week",
    "months": "Month by month",
    "streak": "Longest streak",
    "peak_day": "Biggest day",
    "repeat": "On repeat",
    "late_night": "Late night",
    "first_last": "First and last",
    "discoveries": "New discoveries",
    "decades": "Decades",
    "oldest": "Oldest albums",
    "personality": "Your listening type",
    "iceberg": "Iceberg",
    "obscurity": "Obscurity",
}
MEDIA_EXTRA = {
    "media_totals": "All-media numbers",
    "anime": "Anime",
    "episodes_summary": "Episodes watched",
    "top_shows_eps": "Top shows by episodes",
    "binge_day": "Biggest binge day",
    "watch_streak": "Watch streak",
    "games_summary": "Games summary",
    "movies_summary": "Movies summary",
    "media_clock": "Activity clock",
    "media_weekday": "Active days",
    "media_months": "Activity by month",
    "media_decades": "Decades (all media)",
    "top_actors": "Most watched actors",
    "top_directors": "Most watched directors",
    "top_writers": "Most watched writers",
    "top_cinematographers": "Most watched cinematographers",
    "top_composers": "Most watched composers",
    "top_studios": "Most watched studios",
    "top_countries": "Countries",
    "top_languages": "Languages",
}
OTHER = {
    "ratings": "Ratings",
    "best_rated": "Best rated",
    "franchises": "Franchises finished",
    "abandoned": "Dropped",
}
SECTIONS = (
    MUSIC | MEDIA_EXTRA | {kind: str(label) for kind, label in Kind.choices} | OTHER
)
DEFAULT = ("totals", "top_artists", "top_albums", "top_songs")
NIGHT = 6
MAX_N = 100
MAX_YEAR = 9998
ICEBERG_CAP = 50
# ListenBrainz listener counts, top of the ice first
TIERS = (
    (100_000, "Everyone knows"),
    (25_000, "Well known"),
    (5_000, "Under the surface"),
    (500, "Deep"),
    (0, "Abyss"),
)


PERSONALITIES = {
    "FNVU": ("The Specialist", "familiar, newer, varied, niche"),
    "FTVC": ("The Jukeboxer", "familiar, timeless, varied, popular"),
    "ENLC": ("The Voyager", "exploratory, newer, loyal, popular"),
    "ENLU": ("The Nomad", "exploratory, newer, loyal, niche"),
    "ETVC": ("The Musicologist", "exploratory, timeless, varied, popular"),
    "ETVU": ("The Time Traveler", "exploratory, timeless, varied, niche"),
    "FNLC": ("The Enthusiast", "familiar, newer, loyal, popular"),
    "ETLC": ("The Top Charter", "exploratory, timeless, loyal, popular"),
    "FNVC": ("The Fan Clubber", "familiar, newer, varied, popular"),
    "ETLU": ("The Maverick", "exploratory, timeless, loyal, niche"),
    "FTLC": ("The Connoisseur", "familiar, timeless, loyal, popular"),
    "FTLU": ("The Replayer", "familiar, timeless, loyal, niche"),
    "FNLU": ("The Devotee", "familiar, newer, loyal, niche"),
    "FTVU": ("The Deep Diver", "familiar, timeless, varied, niche"),
    "ENVC": ("The Early Adopter", "exploratory, newer, varied, popular"),
    "ENVU": ("The Adventurer", "exploratory, newer, varied, niche"),
}


class BadWrappedError(ValueError):
    """A parameter that cannot be used."""


def number(params, name, default, low, high):
    """Return a checked whole number parameter."""
    raw = str(params.get(name) or "").strip()
    if not raw:
        return default
    if not raw.isdecimal() or not low <= int(raw) <= high:
        msg = f"{name} must be {low} to {high}"
        raise BadWrappedError(msg)
    return int(raw)


def _day(value, tz):
    try:
        day = date.fromisoformat(str(value))
    except ValueError as exc:
        msg = "from and to must be YYYY-MM-DD"
        raise BadWrappedError(msg) from exc
    if not 1 < day.year <= MAX_YEAR:
        msg = "date out of range"
        raise BadWrappedError(msg)
    return datetime(day.year, day.month, day.day, tzinfo=tz)


def period(params, user, tz, now=None):  # noqa: C901, PLR0911
    """Return (key, label, start, end, previous_start); half-open, None is open."""
    now = (now or timezone.now()).astimezone(tz)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    year = number(params, "year", 0, 2, MAX_YEAR)
    key = "year_number" if year else params.get("period") or "30d"
    label = PERIODS.get(key, "")
    if key == "year_number":
        start = datetime(year, 1, 1, tzinfo=tz)
        return (
            key,
            str(year),
            start,
            start.replace(year=year + 1),
            start.replace(year=year - 1),
        )
    if key in ("7d", "30d"):
        span = timedelta(days=int(key[:-1]))
        return key, label, now - span, None, now - 2 * span
    if key == "week":
        first = 6 if user.week_start_day == "sunday" else 0
        start = midnight - timedelta(days=(midnight.weekday() - first) % 7)
        return key, label, start, None, start - timedelta(days=7)
    if key in ("month", "last_month"):
        start, end = midnight.replace(day=1), None
        if key == "last_month":
            start, end = (start - timedelta(days=1)).replace(day=1), start
        return key, label, start, end, (start - timedelta(days=1)).replace(day=1)
    if key in ("year", "last_year"):
        start, end = midnight.replace(month=1, day=1), None
        if key == "last_year":
            start, end = start.replace(year=start.year - 1), start
        return key, label, start, end, start.replace(year=start.year - 1)
    if key == "all":
        return key, label, None, None, None
    if key == "custom":
        start = _day(params.get("from"), tz)
        end = _day(params.get("to") or midnight.date().isoformat(), tz)
        end += timedelta(days=1)
        if end <= start:
            msg = "to is before from"
            raise BadWrappedError(msg)
        label = f"{start:%d %b %Y} to {end - timedelta(days=1):%d %b %Y}"
        return key, label, start, end, start - (end - start)
    msg = "period must be one of " + ", ".join(PERIODS)
    raise BadWrappedError(msg)


def options(params):
    """Return the checked data options; params is a QueryDict or a plain dict."""
    if hasattr(params, "getlist"):
        asked = params.getlist("sections")
    else:
        asked = [params.get("sections") or ""]
    sections = [s.strip() for part in asked for s in part.split(",") if s.strip()]
    bad = [s for s in sections if s not in SECTIONS]
    if bad:
        msg = "unknown section: " + bad[0]
        raise BadWrappedError(msg)
    metric = params.get("metric") or "plays"
    if metric not in ("plays", "minutes"):
        msg = "metric must be plays or minutes"
        raise BadWrappedError(msg)
    hidden = str(params.get("hide") or "").split(",")
    return {
        "sections": list(dict.fromkeys(sections)) or list(DEFAULT),
        "n": number(params, "n", 5, 1, MAX_N),
        "metric": metric,
        "hide": {h.strip().casefold() for h in hidden if h.strip()},
        "night_from": number(params, "night_from", 0, 0, 23),
        "night_to": number(params, "night_to", NIGHT, 0, 24),
    }


def _row(name, value="", sub="", art=None, move=""):
    return {"name": str(name), "sub": sub, "value": value, "art": art, "move": move}


def _plays(user, start, end, tz):
    """Return every listen in range as a small dict, artists split and albums set."""
    fields = (
        "listened_at",
        "artist",
        "track",
        "release",
        "name_key",
        "played_ms",
        "track_ms",
        "song_id",
        "song__release_id",
        "raw",
    )
    rows = stats.listens(user, start, end).order_by("listened_at").values_list(*fields)
    by_song = defaultdict(list)
    through = Track.artists.through.objects.filter(track__user=user)
    for song_id, name in through.values_list("track_id", "artist__name"):
        by_song[song_id].append(name)
    plays = []
    for at, artist, track, release, key, played, length, song, album, raw in rows:
        info = raw.get("additional_info") if isinstance(raw, dict) else None
        tags = info.get("tags") if isinstance(info, dict) else None
        plays.append(
            {
                "at": at.astimezone(tz),
                "artists": by_song.get(song) or split_artists(artist) or [artist],
                "artist": artist,
                "track": track,
                "album": release,
                "album_id": album,
                "key": key,
                "ms": played or length or 0,
                "tags": tags if isinstance(tags, list) else [],
            }
        )
    return plays


class _Music:
    """Everything computed from the listens of one period."""

    def __init__(self, user, plays, opts):
        self.user, self.opts = user, opts
        hide = opts["hide"]
        self.plays = [
            p
            for p in plays
            if not hide
            or not (
                hide & {a.casefold() for a in p["artists"]}
                or p["track"].casefold() in hide
                or p["album"].casefold() in hide
            )
        ]
        self.releases = {
            title.casefold(): pk
            for pk, title in Release.objects.filter(user=user).values_list(
                "pk", "title"
            )
        }
        self.ranks = {w: self._rank(w) for w in ("artists", "albums", "songs")}

    def album_art(self, play):
        pk = play["album_id"] or self.releases.get(play["album"].casefold())
        return ("release", pk) if pk else None

    def _rank(self, what):
        """Return [(key, weight, plays, sample play)] best first."""
        weight, count, sample = Counter(), Counter(), {}
        minutes = self.opts["metric"] == "minutes"
        for play in self.plays:
            if what == "artists":
                keys = play["artists"]
            elif what == "albums":
                keys = [play["album"].casefold()] if play["album"] else []
            else:
                keys = [play["key"]]
            for key in keys:
                count[key] += 1
                weight[key] += play["ms"] / 60000 if minutes else 1
                sample[key] = play
        order = sorted(weight, key=lambda k: (-weight[k], -count[k], str(k)))
        return [(k, weight[k], count[k], sample[k]) for k in order]

    def value(self, weight):
        unit = "min" if self.opts["metric"] == "minutes" else "plays"
        return f"{round(weight):,} {unit}"

    def artist_art(self, name):
        albums = Counter(
            self.album_art(p) for p in self.plays if p["album"] and name in p["artists"]
        )
        albums.pop(None, None)
        return ("artist", name, *[ref[1] for ref, _ in albums.most_common(3)])

    def top(self, what, previous):
        before = {}
        if previous is not None:
            before = {k: i for i, (k, *_) in enumerate(previous.ranks[what])}
        rows = []
        for i, (key, weight, _, play) in enumerate(self.ranks[what][: self.opts["n"]]):
            if what == "artists":
                row = _row(key, self.value(weight), art=self.artist_art(key))
            else:
                name = play["album"] if what == "albums" else play["track"]
                row = _row(
                    name, self.value(weight), play["artist"], self.album_art(play)
                )
            if previous is not None:
                was = before.get(key)
                if was is None:
                    row["move"] = "new"
                elif was != i:
                    row["move"] = f"up {was - i}" if was > i else f"down {i - was}"
            rows.append(row)
        return rows

    def top_artists(self, previous):
        return self.top("artists", previous)

    def top_albums(self, previous):
        return self.top("albums", previous)

    def top_songs(self, previous):
        return self.top("songs", previous)

    def numbers(self):
        return {
            "Plays": len(self.plays),
            "Minutes": round(sum(p["ms"] for p in self.plays) / 60000),
            "Artists": len(self.ranks["artists"]),
            "Albums": len(self.ranks["albums"]),
            "Songs": len(self.ranks["songs"]),
            "Days with music": len({p["at"].date() for p in self.plays}),
        }

    def totals(self, previous):
        before = previous.numbers() if previous is not None else {}
        rows = []
        for name, value in self.numbers().items():
            move = ""
            if before.get(name):
                move = f"{(value - before[name]) * 100 / before[name]:+.0f}%"
            rows.append(_row(name, f"{value:,}", move=move))
        return rows

    def clock(self, _previous):
        hours = Counter(p["at"].hour for p in self.plays)
        return [_row(f"{h:02d}:00", hours[h]) for h in range(24)]

    def weekday(self, _previous):
        days = Counter(p["at"].weekday() for p in self.plays)
        monday = date(2001, 1, 1)
        return [_row(f"{monday + timedelta(d):%A}", days[d]) for d in range(7)]

    def months(self, _previous):
        artists, total = defaultdict(Counter), Counter()
        for play in self.plays:
            month = (play["at"].year, play["at"].month)
            artists[month].update(play["artists"])
            total[month] += 1
        rows = []
        for month in sorted(total):
            best = artists[month].most_common(1)[0][0]
            name = f"{date(*month, 1):%b %Y}"
            rows.append(_row(name, total[month], best, self.artist_art(best)))
        return rows

    def streak(self, _previous):
        best, run, last, end = 0, 0, None, None
        for day in sorted({p["at"].date() for p in self.plays}):
            run = run + 1 if last and (day - last).days == 1 else 1
            last = day
            if run > best:
                best, end = run, day
        if not best:
            return []
        start = end - timedelta(days=best - 1)
        return [_row(f"{start:%d %b} to {end:%d %b %Y}", f"{best} days")]

    def peak_day(self, _previous):
        days = Counter(p["at"].date() for p in self.plays)
        return [
            _row(f"{d:%a %d %b %Y}", f"{n:,} plays") for d, n in days.most_common(1)
        ]

    def repeat(self, _previous):
        found = Counter((p["key"], p["at"].date()) for p in self.plays)
        (key, day), times = found.most_common(1)[0]
        play = next(p for p in self.plays if p["key"] == key)
        sub = f"{play['artist']}, {day:%d %b}"
        return [_row(play["track"], f"{times}x in a day", sub, self.album_art(play))]

    def late_night(self, _previous):
        low, high = self.opts["night_from"], self.opts["night_to"]

        def night(hour):
            return low <= hour < high if low <= high else hour >= low or hour < high

        picked = [p for p in self.plays if night(p["at"].hour)]
        sample = {p["key"]: p for p in picked}
        counts = Counter(p["key"] for p in picked).most_common(self.opts["n"])
        return [
            _row(
                sample[k]["track"],
                f"{n} plays",
                sample[k]["artist"],
                self.album_art(sample[k]),
            )
            for k, n in counts
        ]

    def first_last(self, _previous):
        ends = (("First", self.plays[0]), ("Last", self.plays[-1]))
        return [
            _row(
                p["track"],
                f"{p['at']:%d %b %H:%M}",
                f"{label}: {p['artist']}",
                self.album_art(p),
            )
            for label, p in ends
        ]

    def new_artists(self, start):
        """Return the ranked artists never heard before the period."""
        if start is None:
            return []
        known = set()
        earlier = stats.listens(self.user, end=start).values_list("artist", flat=True)
        for text in earlier.order_by().distinct():
            known.update(a.casefold() for a in split_artists(text) or [text])
        return [r for r in self.ranks["artists"] if r[0].casefold() not in known]

    def discoveries(self, start):
        fresh = self.new_artists(start)
        if not fresh:
            return []
        head = _row(f"{len(fresh):,} new artists")
        return [head] + [
            _row(name, self.value(weight), art=self.artist_art(name))
            for name, weight, *_ in fresh[: self.opts["n"]]
        ]

    def genres(self, lookups):
        found = Counter()
        for play in self.plays:
            found.update(str(t).title() for t in play["tags"])
        if not found:
            for name, _, plays, _ in self.ranks["artists"][:15]:
                for tag in lookups.artist_tags(name):
                    found[tag.title()] += plays
        return [_row(g, f"{n:,}") for g, n in found.most_common(self.opts["n"])]

    def album_years(self, lookups):
        """Return [(year, album, artist, plays, art)] for the top albums."""
        found = []
        for _, _, plays, play in self.ranks["albums"][:40]:
            art = self.album_art(play)
            year = lookups.album_year(art[1]) if art else None
            if year:
                found.append((year, play["album"], play["artist"], plays, art))
        return found

    def decades(self, lookups):
        found = Counter()
        for year, *_, plays, _ in self.album_years(lookups):
            found[year - year % 10] += plays
        return [_row(f"{d}s", f"{n:,} plays") for d, n in found.most_common()]

    def oldest(self, lookups):
        rows = sorted(self.album_years(lookups), key=lambda r: r[0])
        return [
            _row(name, str(year), artist, art)
            for year, name, artist, _, art in rows[: self.opts["n"]]
        ]

    def personality(self, start, lookups=None):
        total = len(self.plays)
        artists_n = max(len(self.ranks["artists"]), 1)
        albums_n = max(len(self.ranks["albums"]), 1)
        new_ratio = len(self.new_artists(start)) / artists_n
        song_ratio = len(self.ranks["songs"]) / total
        top_share = self.ranks["artists"][0][2] / total
        album_avg = total / albums_n
        singles_share = (
            sum(1 for a in self.ranks["albums"] if a[2] <= 2) / albums_n  # noqa: PLR2004
        )
        # 4-letter MBTI-style listening personality (16 types)
        fe = "E" if new_ratio >= 0.30 else "F"  # noqa: PLR2004
        lv = "V" if song_ratio >= 0.55 else "L"  # noqa: PLR2004
        tn = "N" if new_ratio >= 0.40 else "T"  # noqa: PLR2004
        if lookups is not None:
            years = [year for year, *_ in self.album_years(lookups)]
            if years:
                recent = sum(1 for y in years if y >= timezone.localdate().year - 3)
                tn = "N" if recent / len(years) >= 0.5 else "T"  # noqa: PLR2004
        cu = "U" if top_share < 0.18 else "C"  # noqa: PLR2004
        if lookups is not None:
            rows = self.listeners(lookups)
            if rows:
                deep = sum(p for _, p, c in rows if c < TIERS[1][0])
                sum_p = sum(p for _, p, _ in rows) or 1
                cu = "U" if deep / sum_p >= 0.4 else "C"  # noqa: PLR2004
        code = fe + tn + lv + cu
        p_name, p_desc = PERSONALITIES.get(code, ("The All-rounder", "balanced taste"))

        # Behavioral habit archetype (12 types)
        night = sum(p["at"].hour < NIGHT for p in self.plays) / total
        morning = sum(6 <= p["at"].hour < 11 for p in self.plays) / total  # noqa: PLR2004
        afternoon = sum(12 <= p["at"].hour < 18 for p in self.plays) / total  # noqa: PLR2004
        evening = sum(18 <= p["at"].hour < 24 for p in self.plays) / total  # noqa: PLR2004
        weekend = sum(p["at"].weekday() >= 5 for p in self.plays) / total  # noqa: PLR2004
        by_day = Counter(p["at"].date() for p in self.plays)
        peak_day = max(by_day.values(), default=0)
        longest, _s, _e = _streak_days(set(by_day))
        habits = (
            (night > 0.25, "Night owl", "a quarter or more of plays before 6am"),  # noqa: PLR2004
            (morning > 0.25, "Early bird", "starts the day with music before 11am"),  # noqa: PLR2004
            (peak_day >= 100, "Marathoner", f"{peak_day:,} plays in a single day"),  # noqa: PLR2004
            (longest >= 14, "Streaker", f"{longest} days straight without skipping"),  # noqa: PLR2004
            (top_share > 0.25, "Devotee", "one artist is over a quarter of everything"),  # noqa: PLR2004
            (
                album_avg >= 4.0 and total >= 20,  # noqa: PLR2004
                "Album purist",
                "plays albums front to back",
            ),
            (
                singles_share >= 0.9 and total >= 20,  # noqa: PLR2004
                "Singles surfer",
                "bounces track to track",
            ),
            (
                song_ratio < 0.35,  # noqa: PLR2004
                "Repeater",
                "the same songs again and again",
            ),
            (
                weekend > 0.45,  # noqa: PLR2004
                "Weekend warrior",
                "lives for Saturday and Sunday sessions",
            ),
            (
                weekend < 0.15 and total >= 15,  # noqa: PLR2004
                "Weekday grinder",
                "soundtracks the workweek",
            ),
            (afternoon > 0.45, "Afternoon cruiser", "peaks between noon and 6pm"),  # noqa: PLR2004
            (evening > 0.45, "Evening ritualist", "winds down with music after 6pm"),  # noqa: PLR2004
            (new_ratio > 0.4, "Explorer", "always hunting for new artists"),  # noqa: PLR2004
            (song_ratio > 0.8, "Wanderer", "almost never the same song twice"),  # noqa: PLR2004
        )
        fallback = ("All-rounder", "a bit of everything")
        matched = [(n, w) for hit, n, w in habits if hit]
        h_name, h_why = matched[0] if matched else fallback
        rows = [
            _row(p_name, code, sub=p_desc),
            _row(h_name, sub=h_why),
        ]
        genre = ""
        if lookups is not None:
            top_g = self.genres(lookups)
            if top_g:
                genre = top_g[0]["name"].split(",")[0].strip().title()
        tags = (genre, *(n for n, _ in matched[:2]))
        parts = [p.replace(" ", "-") for p in tags if p]
        if len(parts) >= 2:  # noqa: PLR2004
            rows.append(_row("-".join(parts), sub="your blended listening persona"))
        return rows

    def listeners(self, lookups):
        """Return (name, plays, listeners) for the top artists."""
        top = self.ranks["artists"][:ICEBERG_CAP]
        counts = lookups.listeners([name for name, *_ in top])
        return [(n, plays, counts[n]) for n, _, plays, _ in top if n in counts]

    def iceberg(self, lookups):
        rows = self.listeners(lookups)
        out, high = [], float("inf")
        for low, tier in TIERS:
            names = [name for name, _, c in rows if low <= c < high]
            high = low
            if rows:
                out.append(_row(tier, sub=", ".join(names[:8]) or "nobody"))
        return out

    def obscurity(self, lookups):
        rows = self.listeners(lookups)
        total = sum(plays for _, plays, _ in rows)
        if not total:
            return []
        deep = sum(plays for _, plays, c in rows if c < TIERS[1][0])
        why = "plays of artists with under 25,000 ListenBrainz listeners"
        return [_row(f"{deep * 100 // total}% obscure", sub=why)]


def hash_key(text):
    """Return a short cache-safe name for any text."""
    return hashlib.sha256(text.casefold().encode()).hexdigest()[:24]


class Lookups:
    """Small cached questions to MusicBrainz and ListenBrainz, a few per request."""

    def __init__(self, user, budget=20, get=requests.get, post=requests.post):
        """Init."""
        self.user, self.budget, self.get, self.post = user, budget, get, post

    def _ask(self, key, url, params, pick):
        key = "wrapped:" + key
        found = cache.get(key)
        if found is not None:
            return found
        if self.budget <= 0:
            return None
        self.budget -= 1
        if "musicbrainz" in url and self.get is requests.get:
            time.sleep(1.1)  # their limit is about one request a second
        try:
            reply = self.get(url, params=params, headers=covers.UA, timeout=8)
            reply.raise_for_status()
            found = pick(reply.json())
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return None
        cache.set(key, found, 30 * 86400)
        return found

    def artist_tags(self, name):
        """Artist tags."""

        def pick(data):
            best = (data.get("artists") or [{}])[0]
            if best.get("score", 0) < covers.MIN_SCORE:
                return []
            tags = sorted(best.get("tags") or [], key=lambda t: -t.get("count", 0))
            return [t["name"] for t in tags[:3]]

        return (
            self._ask(
                f"tags:{hash_key(name)}",
                "https://musicbrainz.org/ws/2/artist",
                {"query": f'artist:"{name}"', "fmt": "json", "limit": 1},
                pick,
            )
            or []
        )

    def album_year(self, pk):
        """Album year."""
        release = Release.objects.filter(pk=pk, user=self.user).first()
        if release is None:
            return None
        if release.work and release.work.first_release_date:
            return release.work.first_release_date.year

        def pick(data):
            # reissues and tributes share a title: the earliest one is the album
            years = [
                str(g.get("first-release-date"))[:4]
                for g in data.get("release-groups") or []
                if g.get("score", 0) >= covers.MIN_SCORE and g.get("first-release-date")
            ]
            return min((int(y) for y in years if y.isdecimal()), default=0)

        query = f'releasegroup:"{release.title}"'
        artist = release.artists.first()
        if artist:
            query += f' AND artist:"{artist.name}"'
        return self._ask(
            f"first-year:{pk}",
            "https://musicbrainz.org/ws/2/release-group",
            {"query": query, "fmt": "json", "limit": 10},
            pick,
        )

    def artist_id(self, name):
        """Return the artist's MusicBrainz id: stored, else looked up once."""
        artist = artist_row(self.user, name)
        if artist and artist.mbid:
            return artist.mbid

        def pick(data):
            best = (data.get("artists") or [{}])[0]
            return best["id"] if best.get("score", 0) >= covers.MIN_SCORE else ""

        return self._ask(
            f"mbid:{hash_key(name)}",
            "https://musicbrainz.org/ws/2/artist",
            {"query": f'artist:"{name}"', "fmt": "json", "limit": 1},
            pick,
        )

    def listeners(self, names):
        """Return {name: how many ListenBrainz users play them}."""
        ids = {name: found for name in names if (found := self.artist_id(name))}
        if not ids:
            return {}
        try:
            reply = self.post(
                "https://api.listenbrainz.org/1/popularity/artist",
                json={"artist_mbids": list(ids.values())},
                headers=covers.UA,
                timeout=15,
            )
            reply.raise_for_status()
            users = {
                row["artist_mbid"]: row["total_user_count"] for row in reply.json()
            }
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return {}
        return {name: users[i] for name, i in ids.items() if users.get(i)}


def _dropped(user, start, end, opts):
    rows = []
    for kind in (
        "movie",
        "season",
        "anime",
        "manga",
        "game",
        "book",
        "comic",
        "boardgame",
    ):
        model = apps.get_model("app", kind)
        qs = model.objects.filter(user=user, status="Dropped")
        # a season has no progress date of its own
        names = {f.name for f in model._meta.get_fields()}
        when = "progressed_at" if "progressed_at" in names else "created_at"
        if start:
            qs = qs.filter(**{f"{when}__gte": start})
        if end:
            qs = qs.filter(**{f"{when}__lt": end})
        rows += [_row(m.item, kind) for m in qs.select_related("item")[: opts["n"]]]
    return [r for r in rows if r["name"].casefold() not in opts["hide"]][: opts["n"]]


def _streak_days(days):
    """Return (longest_length, start_date, end_date) for sorted distinct dates."""
    if not days:
        return 0, None, None
    ordered = sorted(days)
    best = run = 1
    best_end = ordered[0]
    for prev, cur in pairwise(ordered):
        if (cur - prev).days == 1:
            run += 1
        else:
            run = 1
        if run > best:
            best = run
            best_end = cur
    return best, best_end - timedelta(days=best - 1), best_end


def _media_extra(  # noqa: C901, PLR0912, PLR0915, PLR0917
    user, opts, wanted, seen_full, works, ratings, entries
):
    """Compute anime, episode-level, game/movie depth, and timeline sections."""
    out = {}
    tz = timezone.get_current_timezone()
    ep_rows = [r for r in seen_full if r[3] is not None]
    work_of = {r[0]: works.get(r[0]) for r in seen_full}
    anime_works = {k: w for k, w in works.items() if "anime" in (w.facets or [])}
    anime_eps = [r for r in ep_rows if r[0] in anime_works]
    tv_eps = [r for r in ep_rows if r[0] not in anime_works]

    def best(found):
        return sorted(
            found, key=lambda w: (-ratings.get(w.pk, 0), -entries[w.pk], w.title)
        )[: opts["n"]]

    def row(work):
        score = ratings.get(work.pk)
        value = rating_stars(score, user) if score else f"{entries[work.pk]}x"
        return _row(work.title, value, art=("work", work.pk))

    if "anime" in wanted:
        found = list(anime_works.values())
        if found:
            sub = f"{len(anime_eps):,} episodes" if anime_eps else ""
            out["anime"] = [
                _row(f"{len(found):,} anime", sub=sub),
                *map(row, best(found)),
            ]
        else:
            out["anime"] = []

    if "episodes_summary" in wanted:
        if ep_rows:
            shows = len({r[0] for r in ep_rows})
            out["episodes_summary"] = [
                _row("Episodes watched", f"{len(ep_rows):,}"),
                _row("Shows & anime", f"{shows:,}"),
                _row("Anime episodes", f"{len(anime_eps):,}"),
                _row("TV episodes", f"{len(tv_eps):,}"),
            ]
        else:
            out["episodes_summary"] = []

    if "top_shows_eps" in wanted:
        counts = Counter(r[0] for r in ep_rows if r[0] in works)
        out["top_shows_eps"] = [
            _row(works[k].title, f"{n} ep" + ("s" if n != 1 else ""), art=("work", k))
            for k, n in counts.most_common(opts["n"])
        ]

    if "binge_day" in wanted:
        by_day = defaultdict(Counter)
        for work_id, _amt, _unit, _part, when in ep_rows:
            if when and work_id in works:
                by_day[timezone.localtime(when, tz).date()][work_id] += 1
        if by_day:
            top_day, counter = max(by_day.items(), key=lambda kv: sum(kv[1].values()))
            top_work_id, top_count = counter.most_common(1)[0]
            top_work = works[top_work_id]
            out["binge_day"] = [
                _row(
                    top_day.strftime("%b %-d, %Y"),
                    f"{sum(counter.values())} eps",
                    sub=f"Mostly {top_work.title} ({top_count})",
                    art=("work", top_work_id),
                )
            ]
        else:
            out["binge_day"] = []

    if "watch_streak" in wanted:
        days = {
            timezone.localtime(r[4], tz).date() for r in seen_full if r[4] is not None
        }
        length, s_day, e_day = _streak_days(days)
        if length:
            sub = (
                s_day.strftime("%b %-d")
                if s_day == e_day
                else f"{s_day.strftime('%b %-d')} to {e_day.strftime('%b %-d, %Y')}"
            )
            out["watch_streak"] = [_row(f"{length} days", sub=sub)]
        else:
            out["watch_streak"] = []

    if "games_summary" in wanted:
        games = [w for w in works.values() if w.kind == Kind.GAME]
        if games:
            game_model = apps.get_model("app", "game")
            item_ids = [w.item_id for w in games if w.item_id]
            minutes = sum(
                p or 0
                for p in game_model.objects.filter(
                    user=user, item_id__in=item_ids
                ).values_list("progress", flat=True)
            )
            rows = [_row("Games logged", f"{len(games):,}")]
            if minutes:
                hours = minutes / 60
                rows.append(_row("Total playtime", f"{hours:,.1f} hrs"))
            rated = [ratings[w.pk] for w in games if w.pk in ratings]
            if rated:
                rows.append(_row("Average rating", f"{sum(rated) / len(rated):.2f}"))
            out["games_summary"] = rows
        else:
            out["games_summary"] = []

    if "movies_summary" in wanted:
        movies = [w for w in works.values() if w.kind == Kind.MOVIE]
        if movies:
            rated = [ratings[w.pk] for w in movies if w.pk in ratings]
            rows = [_row("Movies watched", f"{len(movies):,}")]
            if rated:
                rows.append(_row("Rated", f"{len(rated):,}"))
                rows.append(_row("Average rating", f"{sum(rated) / len(rated):.2f}"))
            out["movies_summary"] = rows
        else:
            out["movies_summary"] = []

    if "media_totals" in wanted:
        movie_n = sum(1 for w in works.values() if w.kind == Kind.MOVIE)
        game_n = sum(1 for w in works.values() if w.kind == Kind.GAME)
        book_n = sum(1 for w in works.values() if w.kind in (Kind.BOOK, Kind.COMIC))
        rows = [
            _row("Titles logged", f"{len(works):,}"),
            _row("Episodes", f"{len(ep_rows):,}"),
            _row("Anime titles", f"{len(anime_works):,}"),
            _row("Movies", f"{movie_n:,}"),
            _row("Games", f"{game_n:,}"),
        ]
        if book_n:
            rows.append(_row("Books & comics", f"{book_n:,}"))
        rated_n = sum(1 for k in works if k in ratings)
        if rated_n:
            rows.append(_row("Ratings given", f"{rated_n:,}"))
        out["media_totals"] = rows if any(r["value"] != "0" for r in rows) else []

    if "media_clock" in wanted:
        hours = Counter(
            timezone.localtime(r[4], tz).hour
            for r in seen_full
            if r[4] is not None and r[0] in work_of and work_of[r[0]] is not None
        )
        out["media_clock"] = (
            [_row(f"{h:02d}", hours[h]) for h in range(24)] if hours else []
        )

    if "media_weekday" in wanted:
        names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
        days = Counter(
            timezone.localtime(r[4], tz).weekday()
            for r in seen_full
            if r[4] is not None and r[0] in work_of and work_of[r[0]] is not None
        )
        out["media_weekday"] = (
            [_row(names[i], days[i]) for i in range(7)] if days else []
        )

    if "media_months" in wanted:
        months = Counter(
            timezone.localtime(r[4], tz).strftime("%Y-%m")
            for r in seen_full
            if r[4] is not None and r[0] in work_of and work_of[r[0]] is not None
        )
        out["media_months"] = [_row(m, months[m]) for m in sorted(months)]

    _fill_people_and_origin(out, works, ratings, opts["n"], wanted)

    return out


CREDIT_SECTIONS = (
    ("top_actors", "actor"),
    ("top_directors", "director"),
    ("top_writers", "writer"),
    ("top_cinematographers", "cinematographer"),
    ("top_composers", "composer"),
    ("top_studios", "studio"),
)


def _ranked_rows(counts, rated, limit):
    rows = []
    for name, n in counts.most_common(limit):
        scores = rated.get(name) or []
        sub = f"avg {sum(scores) / len(scores):.1f}/5" if scores else ""
        rows.append(_row(name, n, sub=sub))
    return rows


def _fill_credit_sections(out, work_ids, ratings, limit, wanted):
    wanted_roles = {role: sec for sec, role in CREDIT_SECTIONS if sec in wanted}
    if not wanted_roles:
        return
    counts = defaultdict(Counter)
    rated = defaultdict(lambda: defaultdict(list))
    for work_id, role, name in Credit.objects.filter(
        work_id__in=work_ids, role__in=wanted_roles
    ).values_list("work_id", "role", "name"):
        counts[role][name] += 1
        if work_id in ratings:
            rated[role][name].append(float(ratings[work_id]))
    for role, sec in wanted_roles.items():
        out[sec] = _ranked_rows(counts[role], rated[role], limit)


def _fill_origin_sections(out, work_ids, ratings, limit, wanted):
    claim_map = {
        sec: field
        for sec, field in (("top_countries", "country"), ("top_languages", "languages"))
        if sec in wanted
    }
    if not claim_map:
        return
    counts = defaultdict(Counter)
    rated = defaultdict(lambda: defaultdict(list))
    for work_id, field, value in FieldClaim.objects.filter(
        work_id__in=work_ids, field__in=claim_map.values()
    ).values_list("work_id", "field", "value"):
        items = value if isinstance(value, list) else [value]
        for label in (str(v or "").strip() for v in items):
            if not label:
                continue
            counts[field][label] += 1
            if work_id in ratings:
                rated[field][label].append(float(ratings[work_id]))
    for sec, field in claim_map.items():
        out[sec] = _ranked_rows(counts[field], rated[field], limit)


def _fill_people_and_origin(out, works, ratings, limit, wanted):
    """Populate Letterboxd-style cast, crew, studio, country, and decade rows."""
    work_ids = list(works.keys())
    if not work_ids:
        return
    if "media_decades" in wanted:
        decades = Counter(
            f"{(w.first_release_date.year // 10) * 10}s"
            for w in works.values()
            if w.first_release_date
        )
        out["media_decades"] = [_row(d, decades[d]) for d in sorted(decades)]
    _fill_credit_sections(out, work_ids, ratings, limit, wanted)
    _fill_origin_sections(out, work_ids, ratings, limit, wanted)


def _media(user, start, end, opts, wanted):  # noqa: C901
    """Sections from everything that is not a listen."""
    qs = Experience.objects.filter(
        user=user, revoked_at=None, superseded_by=None, ended_at__isnull=False
    )
    if start:
        qs = qs.filter(ended_at__gte=start)
    if end:
        qs = qs.filter(ended_at__lt=end)
    seen_full = list(
        qs.annotate(subject_id=insight.SUBJECT_WORK).values_list(
            "subject_id", "amount", "amount_unit", "part_id", "ended_at"
        )
    )
    seen = [(w, a, u) for w, a, u, _p, _e in seen_full]
    entries = Counter(work for work, *_ in seen)
    works = Work.objects.select_related("item").in_bulk(entries)
    works = {k: w for k, w in works.items() if w.title.casefold() not in opts["hide"]}
    ratings = insight._work_ratings(user)

    def best(found):
        order = sorted(
            found, key=lambda w: (-ratings.get(w.pk, 0), -entries[w.pk], w.title)
        )
        return order[: opts["n"]]

    def row(work):
        score = ratings.get(work.pk)
        value = rating_stars(score, user) if score else f"{entries[work.pk]}x"
        return _row(work.title, value, art=("work", work.pk))

    out = _media_extra(user, opts, wanted, seen_full, works, ratings, entries)
    for key in wanted:
        if key in out:
            continue
        if key in Kind.values:
            found = [w for w in works.values() if w.kind == key]
            amounts = Counter()
            for work_id, amount, unit in seen:
                if amount and unit and work_id in works and works[work_id].kind == key:
                    amounts[unit] += amount
            sub = ", ".join(f"{n:,} {u}" for u, n in amounts.items())
            head = _row(f"{len(found):,} titles", sub=sub)
            out[key] = [head, *map(row, best(found))] if found else []
        elif key == "best_rated":
            out[key] = [
                row(w) for w in best([w for w in works.values() if w.pk in ratings])
            ]
        elif key == "ratings":
            scores = Counter(ratings[k] for k in works if k in ratings)
            out[key] = [
                _row(rating_stars(s, user), scores[s])
                for s in sorted(scores, reverse=True)
            ]
        elif key == "franchises":
            first = start or datetime(
                1900, 1, 1, tzinfo=timezone.get_current_timezone()
            )
            nodes = tree_map.finished_between(user, first, end or timezone.now())
            out[key] = [_row(node.name) for node in nodes][: opts["n"]]
        elif key == "abandoned":
            out[key] = _dropped(user, start, end, opts)
    return out


def build(user, params, tz, lookups=None, now=None):
    """Return the whole report for one request."""
    opts = options(params)
    key, label, start, end, before = period(params, user, tz, now)
    lookups = lookups or Lookups(user)
    wanted = opts["sections"]
    content, music, previous = {}, None, None
    if set(wanted) & set(MUSIC):
        music = _Music(user, _plays(user, start, end, tz), opts)
        if before is not None:
            old = _plays(user, before, start, tz)
            previous = _Music(user, old, opts) if old else None
    for name in wanted:
        if name not in MUSIC or not music.plays:
            continue
        if name == "top_genres":
            content[name] = music.genres(lookups)
        elif name in ("decades", "oldest", "iceberg", "obscurity"):
            content[name] = getattr(music, name)(lookups)
        elif name == "discoveries":
            content[name] = music.discoveries(start)
        elif name == "personality":
            content[name] = music.personality(start, lookups)
        else:
            content[name] = getattr(music, name)(previous)
    others = [name for name in wanted if name not in MUSIC]
    if others:
        content |= _media(user, start, end, opts, others)
    return {
        "period": key,
        "label": label,
        "user": user.username,
        "start": start.isoformat() if start else None,
        "end": end.isoformat() if end else None,
        "sections": [
            {"key": name, "title": SECTIONS[name], "rows": content[name]}
            for name in wanted
            if content.get(name)
        ],
    }


def top_song_ids(report):
    """Return the Navidrome ids of the report's top songs that Navidrome knows."""
    ids = []
    for section in report["sections"]:
        if section["key"] != "top_songs":
            continue
        for row in section["rows"]:
            query = f"{row['sub']} {row['name']}"
            reply = covers.subsonic("search3", query=query, songCount=5)
            reply.raise_for_status()
            found = reply.json().get("subsonic-response", {}).get("searchResult3", {})
            for song in found.get("song") or []:
                if song.get("title", "").casefold() == row["name"].casefold():
                    ids.append(song["id"])
                    break
    return ids


def artist_row(user, name):
    """Return the stored artist for a name, else None."""
    return Artist.objects.filter(user=user, name__iexact=name).first()
