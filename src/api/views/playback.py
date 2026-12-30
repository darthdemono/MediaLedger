"""Plugin playback endpoint for movies, shows, anime, and generic video players."""

from datetime import timedelta
from http import HTTPStatus as HTTP  # noqa: N814

from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import views as drf_views
from rest_framework.response import Response

from api.exceptions import ApiError
from listens import live, now
from listens.models import NowPlaying

VIDEO_KINDS = set(live.VIDEO_KINDS)


def _label(data):
    source = str(data.get("source") or "Player").strip()[:60] or "Player"
    return f"video:{source}"


def _seconds(value):
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return max(0.0, float(value))


def _bad_request(message):
    raise ApiError(message, HTTP.BAD_REQUEST)


# /api/v1/playback/
class PlaybackView(drf_views.APIView):
    """Push or list active video playback (movies, shows, anime, videos)."""

    read_scope = "videos:read"
    write_scope = "videos:submit"

    @extend_schema(
        operation_id="playback_get",
        summary="List active video playback",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        """Return active movie, episode, anime, and video rows for this user."""
        rows = []
        for row in now.active(request.user):
            if row.client not in VIDEO_KINDS:
                continue
            elapsed, total, _ = now.progress(row)
            rows.append(
                {
                    "kind": row.client,
                    "title": row.track,
                    "sub": row.release,
                    "source": row.source.removeprefix("video:") or "Player",
                    "elapsed": elapsed,
                    "total": total,
                    "image": row.artist,
                }
            )
        return Response({"results": rows})

    @extend_schema(
        operation_id="playback_post",
        summary="Push or clear active video playback",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        """Store, refresh, or clear a live movie/show/anime/video heartbeat."""
        data = request.data if isinstance(request.data, dict) else {}
        label = _label(data)
        if data.get("stopped"):
            NowPlaying.objects.filter(user=request.user, source=label).delete()
            return Response({"status": "ok"})
        kind = str(data.get("kind") or "video").strip().lower()
        if kind not in VIDEO_KINDS:
            _bad_request("Invalid kind: expected movie, episode, anime, or video.")
        title = str(data.get("title") or "").strip()[:300]
        if not title:
            _bad_request("Missing title.")
        sub = str(data.get("sub") or data.get("series") or "").strip()[:500]
        duration = _seconds(data.get("duration", data.get("total")))
        position = _seconds(data.get("position", data.get("elapsed"))) or 0.0
        started = timezone.now() - timedelta(seconds=position)
        NowPlaying.objects.update_or_create(
            user=request.user,
            source=label,
            defaults={
                "artist": str(data.get("image") or "").strip()[:500],
                "track": title,
                "release": sub,
                "track_ms": int(duration * 1000) if duration else None,
                "client": kind,
                "started_at": started,
            },
        )
        return Response({"status": "ok"})
