"""Shared pieces for the web API: errors, paging, time windows and serialisation."""

from datetime import timedelta

from django.http import JsonResponse
from django.utils import timezone

from listens.models import Listen

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
PERIOD_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
PERIODS = (*PERIOD_DAYS, "all_time")


def error(status, message):
    """Return a JSON error body with the given status."""
    return JsonResponse({"error": message}, status=status)


def int_param(request, name, default):
    """Return an int query parameter, or default if missing or not a number."""
    try:
        return int(request.GET.get(name, ""))
    except ValueError:
        return default


def page_params(request):
    """Return (page, limit, offset): page is at least 1, limit is 1 to MAX_LIMIT."""
    page = max(1, int_param(request, "page", 1))
    limit = min(MAX_LIMIT, max(1, int_param(request, "limit", DEFAULT_LIMIT)))
    return page, limit, (page - 1) * limit


def period_start(request):
    """Return (start, error_response). start is None for all_time (the default)."""
    period = request.GET.get("period", "all_time")
    if period not in PERIODS:
        return None, error(400, "period must be one of " + ", ".join(PERIODS))
    days = PERIOD_DAYS.get(period)
    return (timezone.now() - timedelta(days=days) if days else None), None


def user_listens(user):
    """Return the user's live listens. Callers slice or aggregate; never iterate all."""
    return Listen.objects.filter(user=user, deleted_at=None)


def windowed(user, start):
    """Return the user's live listens since start (or all), with no default ordering."""
    qs = user_listens(user)
    if start:
        qs = qs.filter(listened_at__gte=start)
    return qs.order_by()


def iso(value):
    """Return an ISO 8601 string, or None for an empty value."""
    return value.isoformat() if value else None


def track_json(title, artist, release="", mbid="", track_ms=None, song_id=None):
    """Return a Koito-style track object; fields MediaLedger lacks are omitted."""
    return {
        "id": song_id,
        "title": title,
        "artists": [{"name": artist}],
        "album": release or None,
        "musicbrainz_id": mbid or None,
        "duration": track_ms // 1000 if track_ms else None,
    }


def longest_streak(days):
    """Return the longest run of consecutive dates in a sorted list."""
    best = run = 0
    prev = None
    for day in days:
        run = run + 1 if prev is not None and day - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = day
    return best


def current_streak(days, today):
    """Return the run of active days ending today (or yesterday) in a date list."""
    found = set(days)
    day = today if today in found else today - timedelta(days=1)
    count = 0
    while day in found:
        count += 1
        day -= timedelta(days=1)
    return count
