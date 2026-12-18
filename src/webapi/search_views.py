"""Search the user's artists, albums and tracks (scope library:read)."""

from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apikeys.scopes import requires_scope
from listens import entities
from webapi.helpers import error

RESULTS_PER_KIND = 10


@login_not_required
@requires_scope("library:read")
@require_GET
def search(request):
    """Up to 10 artists, albums and tracks whose names contain q. Empty q is a 400."""
    q = request.GET.get("q", "").strip()
    if not q:
        return error(400, "q is required")
    artists, albums, tracks = entities.search(
        request.api_caller.user, q, limit=RESULTS_PER_KIND
    )
    return JsonResponse(
        {
            "artists": [
                {"id": a.id, "name": a.name, "musicbrainz_id": a.mbid or None}
                for a in artists
            ],
            "albums": [
                {"id": a.id, "title": a.title, "musicbrainz_id": a.mbid or None}
                for a in albums
            ],
            "tracks": [
                {
                    "id": t.id,
                    "title": t.title,
                    "artist": t.artist_text,
                    "musicbrainz_id": t.mbid or None,
                    "duration": t.duration_ms // 1000 if t.duration_ms else None,
                }
                for t in tracks
            ],
        }
    )
