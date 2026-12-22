"""Listen history and what is playing now (scope listens:read)."""

from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apikeys.scopes import requires_scope
from listens import now
from listens.entities import split_artists
from listens.ingest import name_key
from listens.models import Track
from webapi.helpers import user_listens
from webapi.params import (
    bad_params,
    envelope,
    id_filter,
    in_range,
    page_params,
    time_range,
)
from webapi.serializers import full_models, image_list, listen_item


@login_not_required
@requires_scope("listens:read")
@require_GET
@bad_params
def listens(request):
    """Newest-first listens, paged, filtered by timeframe and one id."""
    page, limit, offset = page_params(request)
    qs = in_range(user_listens(request.api_caller.user), *time_range(request))
    qs = id_filter(request, qs, ("track_id", "album_id", "artist_id"))
    rows = (
        qs.select_related("song")
        .prefetch_related("song__artists")
        .order_by("-listened_at", "-pk")[offset : offset + limit]
    )
    return envelope([listen_item(row) for row in rows], qs.count(), page, limit)


def _playing_track(user, row):
    """Return the full Track for a now-playing row (zero values when unknown)."""
    if row is not None:
        key = name_key(row.artist, row.track)
        pk = Track.objects.filter(user=user, key=key).values_list("pk", flat=True)
        found = full_models(user, "tracks", list(pk))
        if found:
            return found[0]
    names = (split_artists(row.artist) or [row.artist]) if row else None
    return {
        "id": 0,
        "title": row.track if row else "",
        "artists": [{"id": 0, "name": n} for n in names] if names else None,
        "musicbrainz_id": None,
        "listen_count": 0,
        "duration": (row.track_ms or 0) // 1000 if row else 0,
        "image": image_list("albums", None)
        if row
        else dict.fromkeys(("xs", "small", "medium", "large", "xl"), ""),
        "album_id": 0,
        "time_listened": 0,
        "first_listen": 0,
        "all_time_rank": 0,
    }


@login_not_required
@requires_scope("listens:read")
@require_GET
def now_playing(request):
    """Return the track playing right now, or currently_playing false."""
    user = request.api_caller.user
    row = now.current(user)
    return JsonResponse(
        {
            "currently_playing": row is not None,
            "started_at": int(row.started_at.timestamp()) if row else 0,
            "track": _playing_track(user, row),
        }
    )
