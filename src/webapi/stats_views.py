"""Listening numbers: stats, summary, first and listen activity (listens:read)."""

from datetime import timedelta

from django.contrib.auth.decorators import login_not_required
from django.db.models import Count, Sum
from django.db.models.functions import (
    Coalesce,
    TruncDate,
    TruncMonth,
    TruncWeek,
    TruncYear,
)
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from apikeys.scopes import requires_scope
from webapi.helpers import (
    current_streak,
    error,
    int_param,
    iso,
    longest_streak,
    period_start,
    user_listens,
    windowed,
)
from webapi.top_views import top_item, top_queryset

STEPS = {"day": TruncDate, "week": TruncWeek, "month": TruncMonth, "year": TruncYear}
DEFAULT_RANGE_DAYS = 365
MAX_RANGE_DAYS = 3650
TOP_N = 5
MINUTE_MS = 60_000


def _ratio(a, b):
    """Return a / b rounded to 2 places, or 0 when b is 0."""
    return round(a / b, 2) if b else 0


def _days(qs):
    """Return the sorted distinct dates with listens in qs."""
    return list(
        qs.annotate(day=TruncDate("listened_at"))
        .values_list("day", flat=True)
        .order_by("day")
        .distinct()
    )


def _counts(qs):
    """Return the headline counts for a listen queryset."""
    ms = qs.aggregate(ms=Sum(Coalesce("played_ms", "track_ms", 0)))["ms"] or 0
    return {
        "listen_count": qs.count(),
        "track_count": qs.values("name_key").distinct().count(),
        "album_count": qs.exclude(release="").values("release").distinct().count(),
        "artist_count": qs.values("artist").distinct().count(),
        "minutes_listened": ms // MINUTE_MS,
    }


def _period_qs(request):
    """Return (queryset, error_response) for the period parameter."""
    start, bad = period_start(request)
    if bad:
        return None, bad
    return windowed(request.api_caller.user, start), None


@login_not_required
@requires_scope("listens:read")
@require_GET
def stats(request):
    """Headline numbers and averages for a period."""
    qs, bad = _period_qs(request)
    if bad:
        return bad
    counts = _counts(qs)
    days = _days(qs)
    return JsonResponse(
        {
            **counts,
            "days_active": len(days),
            "longest_streak": longest_streak(days),
            "avg_daily_plays": _ratio(counts["listen_count"], len(days)),
            "tracks_per_artist": _ratio(counts["track_count"], counts["artist_count"]),
            "albums_per_artist": _ratio(counts["album_count"], counts["artist_count"]),
        }
    )


@login_not_required
@requires_scope("listens:read")
@require_GET
def summary(request):
    """Headline counts plus the top five artists, tracks and albums for a period."""
    qs, bad = _period_qs(request)
    if bad:
        return bad
    return JsonResponse(
        {
            **_counts(qs),
            "top_artists": [
                top_item("artists", r) for r in top_queryset("artists", qs)[:TOP_N]
            ],
            "top_tracks": [
                top_item("tracks", r) for r in top_queryset("tracks", qs)[:TOP_N]
            ],
            "top_albums": [
                top_item("albums", r) for r in top_queryset("albums", qs)[:TOP_N]
            ],
        }
    )


@login_not_required
@requires_scope("listens:read")
@require_GET
def first_activity(request):
    """Time of the user's first listen, or null when there are none."""
    first = (
        user_listens(request.api_caller.user)
        .order_by("listened_at")
        .values_list("listened_at", flat=True)
        .first()
    )
    return JsonResponse({"time": iso(first)})


@login_not_required
@requires_scope("listens:read")
@require_GET
def listen_activity(request):
    """Listen counts per step over the last range days, plus the current streak."""
    step = request.GET.get("step", "day")
    if step not in STEPS:
        return error(400, "step must be day, week, month or year")
    days = min(MAX_RANGE_DAYS, max(1, int_param(request, "range", DEFAULT_RANGE_DAYS)))
    since = timezone.now() - timedelta(days=days)
    qs = windowed(request.api_caller.user, since)
    rows = (
        qs.annotate(start=STEPS[step]("listened_at"))
        .values("start")
        .annotate(n=Count("id"))
        .order_by("start")
    )
    activity = [{"start": iso(r["start"]), "listen_count": r["n"]} for r in rows]
    streak = current_streak(_days(qs), timezone.localdate())
    return JsonResponse({"activity": activity, "streak": streak})
