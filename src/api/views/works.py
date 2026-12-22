"""Works, logging, diary, wants and the to-do views."""

from http import HTTPStatus as HTTP  # noqa: N814

from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.response import Response

from api.exceptions import ApiError
from api.schemas import BadRequestResponse, NotFoundResponse, list_path_param
from api.scopes import LibraryView
from api.serializers_read import (
    DiaryEntrySerializer,
    LogSerializer,
    PaginatedDiarySerializer,
    PaginatedPossessionsSerializer,
    PaginatedVideosSerializer,
    PaginatedWantsSerializer,
    PaginatedWorksSerializer,
    PossessionSerializer,
    RatingSerializer,
    VideoSerializer,
    WantInputSerializer,
    WantSerializer,
    WorkDetailSerializer,
    WorkSummarySerializer,
)
from catalog.models import Kind, Work
from ledger import diary, queues, services
from ledger.models import Experience, Opinion, Progress
from social import wants

from .pages import page_response, page_schema

WORK_ID = list_path_param("work_id", "The ID of the work.")


def get_work(work_id):
    """Return the work or raise a 404."""
    work = Work.objects.filter(pk=work_id).select_related("item").first()
    if work is None:
        msg = "Work not found."
        raise ApiError(msg, HTTP.NOT_FOUND)
    return work


def validated(serializer, request):
    """Return the validated body; a bad one is a 400."""
    body = serializer(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


# /api/v1/works/
class WorksView(LibraryView):
    """The catalog of works."""

    serializer_class = PaginatedWorksSerializer

    @page_schema(
        "works_get",
        "Search works",
        PaginatedWorksSerializer,
        [
            OpenApiParameter(name="q", location=OpenApiParameter.QUERY),
            OpenApiParameter(
                name="kind", location=OpenApiParameter.QUERY, enum=Kind.values
            ),
        ],
    )
    def get(self, request):
        """List works by title, optionally filtered."""
        rows = Work.objects.select_related("item").order_by("title", "id")
        if q := request.GET.get("q", "").strip():
            rows = rows.filter(title__icontains=q)
        if kind := request.GET.get("kind"):
            rows = rows.filter(kind=kind)
        return page_response(request, rows, WorkSummarySerializer)


# /api/v1/works/[work_id]/
class WorkDetailView(LibraryView):
    """One work with its ids and my state."""

    serializer_class = WorkDetailSerializer

    @extend_schema(
        operation_id="work_detail_get",
        summary="Get a work",
        parameters=[WORK_ID],
        responses={200: WorkDetailSerializer, 404: NotFoundResponse},
    )
    def get(self, request, work_id):
        """Retrieve a work."""
        work = get_work(work_id)
        work.ids = work.external_ids.all()
        work.progress_rows = Progress.objects.filter(user=request.user, work=work)
        work.my_rating = (
            Opinion.objects.filter(user=request.user, work=work, experience=None)
            .values_list("rating", flat=True)
            .first()
        )
        work.wanted = wants.is_wanted(request.user, work)
        return Response(WorkDetailSerializer(work).data)


# /api/v1/works/[work_id]/log/
class WorkLogView(LibraryView):
    """Log a viewing, play or read."""

    serializer_class = LogSerializer

    @extend_schema(
        operation_id="work_log_post",
        summary="Log a work",
        parameters=[WORK_ID],
        request=LogSerializer,
        responses={
            201: OpenApiResponse(DiaryEntrySerializer, description="Logged"),
            400: BadRequestResponse,
            404: NotFoundResponse,
        },
    )
    def post(self, request, work_id):
        """Add one diary entry."""
        work = get_work(work_id)
        data = validated(LogSerializer, request)
        entry = services.log_experience(
            request.user,
            work,
            when=data.get("when"),
            rating=data.get("rating"),
            review=data.get("review", ""),
            spoiler=data.get("spoiler", False),
        )
        entry.opinion = entry.opinions.first()
        return Response(DiaryEntrySerializer(entry).data, status=HTTP.CREATED)


# /api/v1/works/[work_id]/rating/
class WorkRatingView(LibraryView):
    """My overall rating of a work."""

    serializer_class = RatingSerializer

    @extend_schema(
        operation_id="work_rating_put",
        summary="Rate a work",
        parameters=[WORK_ID],
        request=RatingSerializer,
        responses={
            200: RatingSerializer,
            400: BadRequestResponse,
            404: NotFoundResponse,
        },
    )
    def put(self, request, work_id):
        """Set the overall rating (null clears it) and review."""
        work = get_work(work_id)
        data = validated(RatingSerializer, request)
        old = Opinion.objects.filter(
            user=request.user, work=work, experience=None
        ).first()
        row = services.set_standing(
            request.user,
            work,
            data["rating"],
            # leaving the review out keeps the stored one
            data.get("review", old.review_md if old else ""),
            spoiler=data.get("spoiler", old.spoiler if old else False),
        )
        return Response(
            RatingSerializer(
                {
                    "rating": row.rating,
                    "review": row.review_md,
                    "spoiler": row.spoiler,
                }
            ).data
        )


# /api/v1/diary/
class DiaryView(LibraryView):
    """Dated entries, newest first."""

    serializer_class = PaginatedDiarySerializer

    @page_schema("diary_get", "Get the diary", PaginatedDiarySerializer)
    def get(self, request):
        """List my dated entries."""
        rows = (
            Experience.objects.filter(
                user=request.user,
                revoked_at=None,
                superseded_by=None,
                work__isnull=False,
                ended_at__isnull=False,
            )
            .select_related("work__item")
            .prefetch_related("opinions")
            .order_by("-ended_at", "-id")
        )

        def serialize(page, *, many):
            for row in page:
                row.opinion = next(iter(row.opinions.all()), None)
            return DiaryEntrySerializer(page, many=many)

        return page_response(request, rows, serialize)


# /api/v1/wants/
class WantsView(LibraryView):
    """What I mean to get to."""

    serializer_class = PaginatedWantsSerializer

    @page_schema("wants_get", "Get wants", PaginatedWantsSerializer)
    def get(self, request):
        """List my open wants."""
        rows = wants.wanted(request.user).order_by("-priority", "id")
        return page_response(request, rows, WantSerializer)

    @extend_schema(
        operation_id="wants_post",
        summary="Add a want",
        request=WantInputSerializer,
        responses={
            201: OpenApiResponse(WantSerializer, description="Added"),
            200: OpenApiResponse(WantSerializer, description="Already wanted"),
            400: BadRequestResponse,
            404: NotFoundResponse,
        },
    )
    def post(self, request):
        """Put a work on the wants; repeating changes nothing."""
        data = validated(WantInputSerializer, request)
        item, made = wants.add_want(
            request.user,
            get_work(data["work_id"]),
            note=data.get("note", ""),
            priority=data.get("priority", 0),
            planned_for=data.get("planned_for"),
        )
        status = HTTP.CREATED if made else HTTP.OK
        return Response(WantSerializer(item).data, status=status)


# /api/v1/wants/[work_id]/
class WantDetailView(LibraryView):
    """Drop one want."""

    serializer_class = WantSerializer

    @extend_schema(
        operation_id="want_delete",
        summary="Remove a want",
        parameters=[WORK_ID],
        responses={204: None, 404: NotFoundResponse},
    )
    def delete(self, request, work_id):
        """Remove the work from my wants."""
        if not wants.remove_want(request.user, get_work(work_id)):
            msg = "Not on your wants."
            raise ApiError(msg, HTTP.NOT_FOUND)
        return Response(status=HTTP.NO_CONTENT)


# /api/v1/rip-queue/
class RipQueueView(LibraryView):
    """Discs I own that are on no server."""

    serializer_class = PaginatedPossessionsSerializer

    @page_schema("rip_queue_get", "Get the rip queue", PaginatedPossessionsSerializer)
    def get(self, request):
        """List the rip queue."""
        return page_response(
            request, queues.rip_queue(request.user), PossessionSerializer
        )


# /api/v1/catch-up/
class CatchUpView(LibraryView):
    """New releases in franchises I follow."""

    serializer_class = PaginatedWorksSerializer

    @page_schema("catch_up_get", "Get the catch-up list", PaginatedWorksSerializer)
    def get(self, request):
        """List the catch-up works."""
        return page_response(
            request, queues.catch_up(request.user), WorkSummarySerializer
        )


# /api/v1/videos/
class VideosView(LibraryView):
    """My videos with channel and playlist."""

    serializer_class = PaginatedVideosSerializer

    @page_schema("videos_get", "Get videos", PaginatedVideosSerializer)
    def get(self, request):
        """List my videos."""
        return page_response(request, diary.videos(request.user), VideoSerializer)
