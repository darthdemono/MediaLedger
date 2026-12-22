"""The Journal overview: numbers for a period, from every medium and music."""

from datetime import timedelta

from django.apps import apps
from django.db.models import Count
from django.utils import timezone

from app.models import MediaTypes, Status
from listens import stats as listen_stats

PERIODS = [
    ("week", "7 days", 7),
    ("month", "30 days", 30),
    ("year", "1 year", 365),
    ("all", "All time", None),
]
KEYS = {key for key, _label, _d in PERIODS}
SKIP = {MediaTypes.SEASON.value, MediaTypes.EPISODE.value}
TOP_GAMES = 8
WEEK, MONTH = 7, 30
TOP_RATED = 5
IMPORT_MINUTES = 24 * 60
RATED = (MediaTypes.MOVIE.value, MediaTypes.TV.value, MediaTypes.ANIME.value)


def start_of(period):
    """Return the start of a period key, or None for all time."""
    days = {key: d for key, _label, d in PERIODS}.get(period)
    return timezone.now() - timedelta(days=days) if days else None


def _models(user, off):
    for media_type in user.get_enabled_media_types():
        section = "game" if media_type == MediaTypes.GAME.value else "media"
        if media_type not in SKIP and section not in off:
            yield media_type, apps.get_model("app", media_type)


def _finished_q(media_type, model, start):
    """Return the filter for "watched or finished since start"."""
    if not start:
        return {}
    if media_type == MediaTypes.TV.value:
        return {"seasons__episodes__end_date__gte": start}
    names = {f.name for f in model._meta.get_fields()}
    date_field = "end_date" if "end_date" in names else "created_at"
    return {f"{date_field}__gte": start}


def _top_rated(user, start, off):
    """Return [(media_type, [media])], the best scored titles watched in the period."""
    out = []
    for media_type, model in _models(user, off):
        if media_type not in RATED:
            continue
        rows = (
            model.objects.filter(user=user, score__isnull=False)
            .filter(**_finished_q(media_type, model, start))
            .select_related("item")
            .order_by("-score", "item__title")
            .distinct()[:TOP_RATED]
        )
        if rows:
            out.append((media_type, list(rows)))
    return out


def _by_medium(user, start, off):
    """Return [{type, completed, added}] for every medium that has something."""
    rows = []
    for media_type, model in _models(user, off):
        mine = model.objects.filter(user=user)
        added = mine.filter(created_at__gte=start) if start else mine
        done = (
            mine.filter(status=Status.COMPLETED.value)
            .filter(**_finished_q(media_type, model, start))
            .distinct()
        )
        counts = {"type": media_type, "completed": done.count(), "added": added.count()}
        if counts["completed"] or counts["added"]:
            rows.append(counts)
    return sorted(rows, key=lambda r: (-r["completed"], -r["added"]))


def play_log(user, start=None, ids=None):
    """Return [(day, game id, minutes)] for play time that history can date.

    A day is the one on which the total was updated. A total imported in one go
    counts as nothing, because when it was played is unknown.
    """
    model = apps.get_model("app", MediaTypes.GAME.value)
    if ids is None:
        # history rows carry no user, so pick them by the user's entry ids
        ids = list(model.objects.filter(user=user).values_list("id", flat=True))
    history = model.history.filter(id__in=ids)
    out, last = [], {}
    rows = history.order_by("history_date", "history_id")
    for pk, when, total in rows.values_list("id", "history_date", "progress"):
        previous, since = last.get(pk, (None, None))
        last[pk] = (total, when)
        if previous is None or total <= previous or (start and when < start):
            continue
        grown = total - previous
        # ponytail: over a day of play is real only if that much time has passed
        elapsed = (when - since).total_seconds() / 60
        if grown <= IMPORT_MINUTES or (previous and grown <= elapsed):
            out.append((timezone.localdate(when), pk, grown))
    return out


def by_bucket(log, weekly):
    """Return [{label, minutes, percent}] per day, or per week from Monday."""
    totals = {}
    for day, _pk, minutes in log:
        key = day - timedelta(days=day.weekday()) if weekly else day
        totals[key] = totals.get(key, 0) + minutes
    top = max(totals.values(), default=1)
    return [
        {"day": key, "minutes": minutes, "percent": round(100 * minutes / top)}
        for key, minutes in sorted(totals.items(), reverse=True)
    ]


def game_play(game):
    """Return one game's dated play time: last 7 days, last 30 and each day."""
    log = play_log(game.user, ids=[game.id])
    today = timezone.localdate()
    return {
        "week": sum(m for day, _pk, m in log if (today - day).days < WEEK),
        "month": sum(m for day, _pk, m in log if (today - day).days < MONTH),
        "days": by_bucket(log, weekly=False)[:14],
    }


def _played(user, start):
    """Return (games, log): games with play time in the period, most first."""
    model = apps.get_model("app", MediaTypes.GAME.value)
    rows = list(model.objects.filter(user=user, progress__gt=0).select_related("item"))
    log = play_log(user, start)
    if start:
        grown = {}
        for _day, pk, minutes in log:
            grown[pk] = grown.get(pk, 0) + minutes
        rows = [g for g in rows if g.id in grown]
    for game in rows:
        game.period_minutes = grown[game.id] if start else game.progress
    return sorted(rows, key=lambda g: (-g.period_minutes, g.item.title)), log


def build(user, period, off=frozenset()):
    """Return everything the overview shows for one user and period.

    off names what to leave out: "game", "media" (every other type) and "music".
    """
    start = start_of(period)
    qs = listen_stats.listens(user, start)
    if "music" in off:
        qs = qs.none()
    games, log = ([], []) if "game" in off else _played(user, start)
    minutes = sum(g.period_minutes for g in games)
    by_medium = _by_medium(user, start, off)
    return {
        "period": period,
        "periods": [(key, label) for key, label, _d in PERIODS],
        "tiles": [
            (
                sum(r["completed"] for r in by_medium),
                "Titles completed",
                "Movies, shows, anime, games, books and comics you marked Completed",
            ),
            (
                sum(r["added"] for r in by_medium),
                "Titles added",
                "New entries on your lists, whatever their status",
            ),
            (qs.count(), "Songs played", "Listens logged"),
            (listen_stats.hours(qs), "Hours of music", "Time spent listening"),
            (
                round(minutes / 60),
                "Hours of games",
                "Play time recorded as played in this period",
            ),
            (len(games), "Games played", "Games whose play time grew"),
        ],
        "by_medium": by_medium,
        "top_games": games[:TOP_GAMES],
        "play_buckets": by_bucket(log, weekly=period in ("year", "all")),
        "play_weekly": period in ("year", "all"),
        "all_time": not start,
        "top_rated": _top_rated(user, start, off),
        "artists": listen_stats.top_artists(qs, 8),
        "tracks": listen_stats.top_tracks(qs, 8),
        "releases": listen_stats.top_releases(qs, 8),
        "max_medium": max([r["completed"] for r in by_medium] + [1]),
    }


def recent_counts(user):
    """Return counts per status for a quick look, used by tests."""
    return dict(
        apps.get_model("app", MediaTypes.GAME.value)
        .objects.filter(user=user)
        .values_list("status")
        .annotate(n=Count("id"))
        .order_by()
    )
