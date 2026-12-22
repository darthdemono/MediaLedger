"""Relations between works, and franchises."""

from http import HTTPStatus as HTTP  # noqa: N814

from django.db.models import Q
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.response import Response

from api.exceptions import ApiError
from api.schemas import NotFoundResponse, list_path_param
from api.scopes import LibraryView
from api.serializers_read import (
    FranchiseDetailSerializer,
    FranchiseSerializer,
    PaginatedFranchisesSerializer,
    PaginatedRelationsSerializer,
    WorkRelationSerializer,
)
from catalog.models import Work
from relations.models import Franchise, Relation

from .pages import page_response, page_schema


# /api/v1/works/[work_id]/relations/
class WorkRelationsView(LibraryView):
    """Relations of one work, both directions, rejected ones left out."""

    serializer_class = PaginatedRelationsSerializer

    @page_schema(
        "work_relations_get",
        "Get the relations of a work",
        PaginatedRelationsSerializer,
        [list_path_param("work_id", "The ID of the work.")],
        code_404=NotFoundResponse,
    )
    def get(self, request, work_id):
        """Retrieve the relations of a work."""
        if not Work.objects.filter(pk=work_id).exists():
            msg = "Work not found."
            raise ApiError(msg, HTTP.NOT_FOUND)
        rows = (
            Relation.objects.filter(Q(from_work=work_id) | Q(to_work=work_id))
            .exclude(status=Relation.Status.REJECTED)
            .select_related("from_work__item", "to_work__item")
            .order_by("type", "id")
        )

        def serialize(page, *, many):
            for row in page:
                out = row.from_work_id == int(work_id)
                row.direction = "out" if out else "in"
                row.work = row.to_work if out else row.from_work
            return WorkRelationSerializer(page, many=many)

        return page_response(request, rows, serialize)


# /api/v1/franchises/
class FranchisesView(LibraryView):
    """Franchises and series."""

    serializer_class = PaginatedFranchisesSerializer

    @page_schema("franchises_get", "Get franchises", PaginatedFranchisesSerializer)
    def get(self, request):
        """Retrieve all franchises and series."""
        rows = Franchise.objects.order_by("name", "id")
        return page_response(request, rows, FranchiseSerializer)


# /api/v1/franchises/[franchise_id]/
class FranchiseDetailView(LibraryView):
    """One franchise with its direct children and works."""

    serializer_class = FranchiseDetailSerializer

    @extend_schema(
        operation_id="franchise_detail_get",
        summary="Get a franchise",
        parameters=[list_path_param("franchise_id", "The ID of the franchise.")],
        responses={
            200: OpenApiResponse(FranchiseDetailSerializer, description="OK"),
            404: NotFoundResponse,
        },
    )
    def get(self, request, franchise_id):  # noqa: ARG002
        """Retrieve a franchise."""
        node = Franchise.objects.filter(pk=franchise_id).first()
        if node is None:
            msg = "Franchise not found."
            raise ApiError(msg, HTTP.NOT_FOUND)
        node.works = Work.objects.filter(franchises__franchise=node).select_related(
            "item",
        )
        return Response(FranchiseDetailSerializer(node).data, status=HTTP.OK)
