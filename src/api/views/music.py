"""Listening history, stats and top lists."""

from http import HTTPStatus as HTTP  # noqa: N814

from django.db.models import Sum
from django.db.models.functions import Coalesce
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.response import Response

from api.exceptions import ApiError
from api.helpers import paginate_data, parse_limit_offset
from api.schemas import BadRequestResponse, NotFoundResponse
from api.scopes import ListensView
from api.serializers_read import (
    ListenSerializer,
    MusicStatsSerializer,
    PaginatedListensSerializer,
    PaginatedTopSerializer,
)
from app.statistics import get_date_range
from listens.models import Artist, Release, Track
from webapi.helpers import user_listens
from webapi.params import in_range
from webapi.serializers import LINKS, ranks, totals

from .pages import page_response, page_schema

DATE_PARAMS = [
    OpenApiParameter(
        name=name,
        type=OpenApiTypes.DATE,
        location=OpenApiParameter.QUERY,
        description=f"Only listens {word} this date (YYYY-MM-DD).",
    )
    for name, word in (("start_date", "from"), ("end_date", "up to"))
]
TOP_KINDS = {
    "artists": (Artist, "name"),
    "albums": (Release, "title"),
    "tracks": (Track, "title"),
}


def _listens(request):
    """Return the user's listens within the requested dates."""
    try:
        start, end = get_date_range(
            request.GET.get("start_date"),
            request.GET.get("end_date"),
        )
    except ValueError:
        msg = "Invalid date format."
        raise ApiError(msg, HTTP.BAD_REQUEST) from None
    return in_range(user_listens(request.user), start, end)


# /api/v1/listens/
class ListensListView(ListensView):
    """Listening history, newest first."""

    serializer_class = PaginatedListensSerializer

    @page_schema("listens_get", "Get listens", PaginatedListensSerializer, DATE_PARAMS)
    def get(self, request):
        """Retrieve the user's listens."""
        rows = _listens(request).order_by("-listened_at", "-id")
        return page_response(request, rows, ListenSerializer)


# /api/v1/music/stats/
class MusicStatsView(ListensView):
    """Headline listening numbers."""

    serializer_class = MusicStatsSerializer

    @extend_schema(
        operation_id="music_stats_get",
        summary="Get listening statistics",
        parameters=DATE_PARAMS,
        responses={
            200: OpenApiResponse(MusicStatsSerializer, description="OK"),
            400: BadRequestResponse,
        },
    )
    def get(self, request):
        """Retrieve counts and listening time."""
        rows = _listens(request)
        total = rows.aggregate(
            ms=Sum(Coalesce("song__duration_ms", "track_ms", 0)),
        )["ms"]
        counts = {
            kind: rows.filter(**{f"{link}__isnull": False})
            .values(link)
            .order_by()
            .distinct()
            .count()
            for kind, link in LINKS.items()
        }
        return Response(
            {
                "listen_count": rows.count(),
                "track_count": counts["tracks"],
                "album_count": counts["albums"],
                "artist_count": counts["artists"],
                "seconds_listened": (total or 0) // 1000,
            },
            status=HTTP.OK,
        )


# /api/v1/music/top/[kind]/
class MusicTopView(ListensView):
    """Most played artists, albums or tracks."""

    serializer_class = PaginatedTopSerializer

    @page_schema(
        "music_top_get",
        "Get the most played artists, albums or tracks",
        PaginatedTopSerializer,
        [
            OpenApiParameter(
                name="kind",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                enum=list(TOP_KINDS),
            ),
            *DATE_PARAMS,
        ],
        code_404=NotFoundResponse,
    )
    def get(self, request, kind):
        """Retrieve a top list; ties share a rank."""
        if kind not in TOP_KINDS:
            msg = "kind must be artists, albums or tracks."
            raise ApiError(msg, HTTP.NOT_FOUND)
        limit, offset = parse_limit_offset(request)
        counted = totals(_listens(request), kind)
        order = sorted(counted, key=lambda pk: (-counted[pk]["n"], pk))
        data = paginate_data(request, order, limit, offset)
        model, field = TOP_KINDS[kind]
        names = dict(
            model.objects.filter(pk__in=data["results"]).values_list("pk", field),
        )
        place = ranks(counted)
        data["results"] = [
            {
                "rank": place[pk],
                "id": pk,
                "name": names[pk],
                "listen_count": counted[pk]["n"],
                "seconds_listened": counted[pk]["ms"] // 1000,
            }
            for pk in data["results"]
        ]
        return Response(data, status=HTTP.OK)
