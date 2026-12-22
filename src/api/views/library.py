"""Ownership: entitlements, possessions and availability."""

from drf_spectacular.utils import OpenApiParameter

from api.scopes import LibraryView
from api.serializers_read import (
    AvailabilitySerializer,
    EntitlementSerializer,
    PaginatedAvailabilitySerializer,
    PaginatedEntitlementsSerializer,
    PaginatedPossessionsSerializer,
    PossessionSerializer,
)
from ownership.models import Availability, Entitlement, Possession

from .pages import page_response, page_schema


def _owned(request, model, filters=()):
    """Return the user's rows of an ownership model, by work title."""
    rows = model.objects.filter(user=request.user)
    for name in filters:
        if value := request.GET.get(name):
            rows = rows.filter(**{name: value})
    return rows.select_related("work__item").order_by("work__title", "id")


def _text_param(name):
    """Build an exact-match query filter parameter."""
    return OpenApiParameter(name=name, location=OpenApiParameter.QUERY)


# /api/v1/library/entitlements/
class EntitlementsView(LibraryView):
    """What the user has a right to access."""

    serializer_class = PaginatedEntitlementsSerializer

    @page_schema(
        "library_entitlements_get",
        "Get entitlements",
        PaginatedEntitlementsSerializer,
        [_text_param("store"), _text_param("kind"), _text_param("state")],
    )
    def get(self, request):
        """Retrieve the user's entitlements."""
        rows = _owned(request, Entitlement, ("store", "kind"))
        if state := request.GET.get("state"):
            rows = rows.filter(status=state)
        return page_response(request, rows, EntitlementSerializer)


# /api/v1/library/possessions/
class PossessionsView(LibraryView):
    """Physical copies and local files."""

    serializer_class = PaginatedPossessionsSerializer

    @page_schema(
        "library_possessions_get",
        "Get possessions",
        PaginatedPossessionsSerializer,
        [_text_param("form")],
    )
    def get(self, request):
        """Retrieve the user's possessions."""
        rows = _owned(request, Possession, ("form",))
        return page_response(request, rows, PossessionSerializer)


# /api/v1/library/availability/
class AvailabilityView(LibraryView):
    """What the user's servers and services hold."""

    serializer_class = PaginatedAvailabilitySerializer

    @page_schema(
        "library_availability_get",
        "Get availability",
        PaginatedAvailabilitySerializer,
        [_text_param("system")],
    )
    def get(self, request):
        """Retrieve the mirrored availability rows."""
        rows = _owned(request, Availability, ("system",))
        return page_response(request, rows, AvailabilitySerializer)
