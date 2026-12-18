"""Top tracks, albums and artists over a period (scope listens:read)."""

from django.contrib.auth.decorators import login_not_required
from django.db.models import Count, Max
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apikeys.scopes import requires_scope
from webapi.helpers import page_params, period_start, track_json, windowed


def top_queryset(kind, qs):
    """Return grouped, ordered rows for a kind; each row carries n (listen count)."""
    if kind == "tracks":
        return (
            qs.values("name_key")
            .annotate(
                n=Count("id"),
                title=Max("track"),
                artist=Max("artist"),
                release=Max("release"),
                ms=Max("track_ms"),
            )
            .order_by("-n", "title")
        )
    if kind == "albums":
        return (
            qs.exclude(release="")
            .values("release")
            .annotate(n=Count("id"), artist=Max("artist"))
            .order_by("-n", "release")
        )
    return qs.values("artist").annotate(n=Count("id")).order_by("-n", "artist")


def top_item(kind, row):
    """Return one Koito-style item for a top-list row."""
    if kind == "tracks":
        item = track_json(row["title"], row["artist"], row["release"], "", row["ms"])
        return {**item, "listen_count": row["n"]}
    if kind == "albums":
        return {
            "title": row["release"],
            "artists": [{"name": row["artist"]}],
            "listen_count": row["n"],
        }
    return {"name": row["artist"], "listen_count": row["n"]}


def _top(request, kind):
    """Return one page of the top list for kind over the requested period."""
    start, bad = period_start(request)
    if bad:
        return bad
    page, limit, offset = page_params(request)
    rows = top_queryset(kind, windowed(request.api_caller.user, start))
    items = [top_item(kind, row) for row in rows[offset : offset + limit]]
    return JsonResponse({"items": items, "page": page, "limit": limit})


@login_not_required
@requires_scope("listens:read")
@require_GET
def top_tracks(request):
    """Most-played tracks."""
    return _top(request, "tracks")


@login_not_required
@requires_scope("listens:read")
@require_GET
def top_albums(request):
    """Most-played albums (listens that carry a release name)."""
    return _top(request, "albums")


@login_not_required
@requires_scope("listens:read")
@require_GET
def top_artists(request):
    """Most-played artists."""
    return _top(request, "artists")
