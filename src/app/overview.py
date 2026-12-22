"""The Journal overview: numbers for a period, from every medium and music."""

from datetime import timedelta

from django.apps import apps
from django.db.models import Count, Sum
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


def start_of(period):
    """Return the start of a period key, or None for all time."""
    days = {key: d for key, _label, d in PERIODS}.get(period)
    return timezone.now() - timedelta(days=days) if days else None


def _models(user, off):
    for media_type in user.get_enabled_media_types():
        section = "game" if media_type == MediaTypes.GAME.value else "media"
        if media_type not in SKIP and section not in off:
            yield media_type, apps.get_model("app", media_type)


def _by_medium(user, start, off):
    """Return [{type, completed, added}] for every medium that has something."""
    rows = []
    for media_type, model in _models(user, off):
        mine = model.objects.filter(user=user)
        added = mine.filter(created_at__gte=start) if start else mine
        done = mine.filter(status=Status.COMPLETED.value)
        if start:
            names = {f.name for f in model._meta.get_fields()}
            date_field = "end_date" if "end_date" in names else "created_at"
            done = done.filter(**{f"{date_field}__gte": start})
        counts = {"type": media_type, "completed": done.count(), "added": added.count()}
        if counts["completed"] or counts["added"]:
            rows.append(counts)
    return sorted(rows, key=lambda r: (-r["completed"], -r["added"]))


def _top_games(user, start):
    """Most played games by tracked time, among those touched in the period."""
    model = apps.get_model("app", MediaTypes.GAME.value)
    rows = model.objects.filter(user=user, progress__gt=0).select_related("item")
    if start:
        rows = rows.filter(progressed_at__gte=start)
    return list(rows.order_by("-progress")[:TOP_GAMES])


def build(user, period, off=frozenset()):
    """Return everything the overview shows for one user and period.

    off names what to leave out: "game", "media" (every other type) and "music".
    """
    start = start_of(period)
    qs = listen_stats.listens(user, start)
    if "music" in off:
        qs = qs.none()
    games = [] if "game" in off else _top_games(user, start)
    game_model = apps.get_model("app", MediaTypes.GAME.value)
    played = game_model.objects.filter(user=user, progress__gt=0)
    if start:
        played = played.filter(progressed_at__gte=start)
    if "game" in off:
        played = played.none()
    minutes = played.aggregate(total=Sum("progress"))["total"] or 0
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
                "Tracked play time of games touched in this period",
            ),
            (played.count(), "Games played", "Games with tracked play time"),
        ],
        "by_medium": by_medium,
        "top_games": games,
        "artists": listen_stats.top_artists(qs, 8),
        "tracks": listen_stats.top_tracks(qs, 8),
        "releases": listen_stats.top_releases(qs, 8),
        "max_medium": max((r["completed"] + r["added"] for r in by_medium), default=1),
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
