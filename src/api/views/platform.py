"""Sports events, plugins and exports."""

from http import HTTPStatus as HTTP  # noqa: N814

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.response import Response

from api.exceptions import ApiError
from api.schemas import BadRequestResponse, NotFoundResponse
from api.scopes import LibraryView
from api.serializers_read import (
    PaginatedSportEventsSerializer,
    PluginSerializer,
    SportEventInputSerializer,
    SportEventSerializer,
)
from integrations import exports, exports_services
from ledger.jsonl_export import export_jsonl
from plugins.views import catalogue
from sports import services
from sports.models import Event

from .pages import page_response, page_schema
from .works import validated

EXPORTS = {
    "csv": ("medialedger.csv", "text/csv", lambda u: "".join(exports.generate_rows(u))),
    "jsonl": (
        "medialedger.jsonl",
        "application/x-ndjson",
        lambda u: "".join(f"{line}\n" for line in export_jsonl(u)),
    ),
    "letterboxd": ("letterboxd.csv", "text/csv", exports_services.letterboxd_csv),
    "goodreads": ("goodreads.csv", "text/csv", exports_services.goodreads_csv),
    "mal-anime": (
        "mal-anime.xml",
        "application/xml",
        lambda u: exports_services.mal_xml(u, "anime"),
    ),
    "mal-manga": (
        "mal-manga.xml",
        "application/xml",
        lambda u: exports_services.mal_xml(u, "manga"),
    ),
}


# /api/v1/sports/events/
class SportsEventsView(LibraryView):
    """Matches, races, concerts and plays."""

    serializer_class = PaginatedSportEventsSerializer

    @page_schema(
        "sports_events_get",
        "Get events",
        PaginatedSportEventsSerializer,
        [
            OpenApiParameter(
                name="followed",
                description="1 for followed and logged events only.",
                location=OpenApiParameter.QUERY,
            )
        ],
    )
    def get(self, request):
        """List events; results are included, so hide them on your side if needed."""
        if request.GET.get("followed") == "1":
            rows = services.followed_events(request.user)
        else:
            rows = Event.objects.order_by("-starts_at", "-id")
        return page_response(request, rows, SportEventSerializer)

    @extend_schema(
        operation_id="sports_events_post",
        summary="Add an event by hand",
        request=SportEventInputSerializer,
        responses={
            201: OpenApiResponse(SportEventSerializer, description="Added"),
            400: BadRequestResponse,
        },
    )
    def post(self, request):
        """Add a manual event."""
        event = services.add_event(**validated(SportEventInputSerializer, request))
        return Response(SportEventSerializer(event).data, status=HTTP.CREATED)


# /api/v1/plugins/
class PluginsView(LibraryView):
    """Installed plugins and what I allowed."""

    serializer_class = PluginSerializer

    @extend_schema(
        operation_id="plugins_get",
        summary="Get plugins",
        responses={200: PluginSerializer(many=True)},
    )
    def get(self, request):
        """List the installed plugins."""
        return Response(PluginSerializer(catalogue(request.user), many=True).data)


# /api/v1/exports/[name]/
class ExportView(LibraryView):
    """Download my data in another service's format."""

    serializer_class = None

    @extend_schema(
        operation_id="exports_get",
        summary="Export my data",
        parameters=[
            OpenApiParameter(
                name="name",
                location=OpenApiParameter.PATH,
                enum=list(EXPORTS),
                required=True,
            )
        ],
        responses={(200, "text/csv"): OpenApiTypes.STR, 404: NotFoundResponse},
    )
    def get(self, request, name):
        """Download one export."""
        if name not in EXPORTS:
            msg = "Unknown export."
            raise ApiError(msg, HTTP.NOT_FOUND)
        filename, content_type, build = EXPORTS[name]
        return HttpResponse(
            build(request.user),
            content_type=content_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
