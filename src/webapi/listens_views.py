"""Listen history and what is playing now (scope listens:read)."""

from datetime import UTC, datetime

from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apikeys.scopes import requires_scope
from listens import now
from webapi.helpers import error, iso, page_params, track_json, user_listens


def _time_bounds(request):
    """Return ({from?, to?}, error_response) from unix-second query parameters."""
    bounds = {}
    for name in ("from", "to"):
        raw = request.GET.get(name, "")
        if not raw:
            continue
        try:
            bounds[name] = datetime.fromtimestamp(int(raw), tz=UTC)
        except (ValueError, OverflowError, OSError):
            return None, error(400, name + " must be a unix timestamp in seconds")
    return bounds, None


@login_not_required
@requires_scope("listens:read")
@require_GET
def listens(request):
    """Newest-first listens, paged, with optional from and to (unix seconds)."""
    bounds, bad = _time_bounds(request)
    if bad:
        return bad
    page, limit, offset = page_params(request)
    qs = user_listens(request.api_caller.user)
    if "from" in bounds:
        qs = qs.filter(listened_at__gte=bounds["from"])
    if "to" in bounds:
        qs = qs.filter(listened_at__lte=bounds["to"])
    total = qs.count()
    rows = qs.order_by("-listened_at")[offset : offset + limit]
    items = [
        {
            "time": iso(row.listened_at),
            "track": track_json(
                row.track,
                row.artist,
                row.release,
                row.recording_mbid,
                row.track_ms,
                row.song_id,
            ),
        }
        for row in rows
    ]
    return JsonResponse({"items": items, "page": page, "limit": limit, "total": total})


@login_not_required
@requires_scope("listens:read")
@require_GET
def now_playing(request):
    """Return the track playing right now, or currently_playing false."""
    row = now.current(request.api_caller.user)
    if row is None:
        return JsonResponse({"currently_playing": False})
    return JsonResponse(
        {
            "currently_playing": True,
            "started_at": int(row.started_at.timestamp()),
            "track": track_json(row.track, row.artist, row.release, "", row.track_ms),
        }
    )
