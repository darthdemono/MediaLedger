"""Serializers of the listens, library and relation read endpoints."""

from rest_framework import serializers

from catalog.models import Work
from listens.models import Listen
from ownership.models import Availability, Entitlement, Possession
from relations.models import Franchise, Relation

from .serializers import PaginationSerializer


class WorkSummarySerializer(serializers.ModelSerializer):
    """A work, as much as is needed to show it."""

    image = serializers.CharField(source="cover")

    class Meta:
        """Model options."""

        model = Work
        fields = ["id", "kind", "title", "first_release_date", "image"]


class ListenSerializer(serializers.ModelSerializer):
    """One listen."""

    class Meta:
        """Model options."""

        model = Listen
        fields = [
            "id",
            "listened_at",
            "artist",
            "track",
            "release",
            "recording_mbid",
            "track_ms",
            "played_ms",
            "client",
        ]


class MusicStatsSerializer(serializers.Serializer):
    """Headline listening numbers."""

    listen_count = serializers.IntegerField()
    track_count = serializers.IntegerField()
    album_count = serializers.IntegerField()
    artist_count = serializers.IntegerField()
    seconds_listened = serializers.IntegerField()


class TopEntrySerializer(serializers.Serializer):
    """One artist, album or track of a top list."""

    rank = serializers.IntegerField()
    id = serializers.IntegerField()
    name = serializers.CharField()
    listen_count = serializers.IntegerField()
    seconds_listened = serializers.IntegerField()


class EntitlementSerializer(serializers.ModelSerializer):
    """A right to access a work."""

    work = WorkSummarySerializer()

    class Meta:
        """Model options."""

        model = Entitlement
        fields = [
            "id",
            "work",
            "store",
            "account",
            "kind",
            "status",
            "acquired_on",
            "price",
            "currency",
            "source",
            "notes",
            "hidden",
        ]


class PossessionSerializer(serializers.ModelSerializer):
    """A physical copy or local file."""

    work = WorkSummarySerializer()

    class Meta:
        """Model options."""

        model = Possession
        fields = [
            "id",
            "work",
            "form",
            "location",
            "condition",
            "barcode",
            "acquired_on",
            "price",
            "currency",
            "notes",
            "disposed_on",
        ]


class AvailabilitySerializer(serializers.ModelSerializer):
    """A work seen on a server or service."""

    work = WorkSummarySerializer()

    class Meta:
        """Model options."""

        model = Availability
        fields = ["id", "work", "system", "system_item_id", "last_seen"]


class WorkRelationSerializer(serializers.ModelSerializer):
    """A relation seen from one of its two works; `work` is the other one."""

    direction = serializers.ChoiceField(choices=["out", "in"])
    work = WorkSummarySerializer()

    class Meta:
        """Model options."""

        model = Relation
        fields = [
            "id",
            "type",
            "direction",
            "status",
            "canon",
            "source",
            "confidence",
            "work",
        ]


class FranchiseSerializer(serializers.ModelSerializer):
    """A franchise or series."""

    class Meta:
        """Model options."""

        model = Franchise
        fields = ["id", "name", "kind", "parent", "wikidata_qid"]


class FranchiseDetailSerializer(FranchiseSerializer):
    """A franchise with its direct children and works."""

    children = FranchiseSerializer(many=True)
    works = WorkSummarySerializer(many=True)

    class Meta(FranchiseSerializer.Meta):
        """Model options."""

        fields = [*FranchiseSerializer.Meta.fields, "children", "works"]


def _page_of(name, child):
    """Build the paginated response serializer of a list endpoint."""
    return type(
        name,
        (serializers.Serializer,),
        {"pagination": PaginationSerializer(), "results": child(many=True)},
    )


PaginatedListensSerializer = _page_of("PaginatedListens", ListenSerializer)
PaginatedTopSerializer = _page_of("PaginatedTop", TopEntrySerializer)
PaginatedEntitlementsSerializer = _page_of(
    "PaginatedEntitlements", EntitlementSerializer
)
PaginatedPossessionsSerializer = _page_of("PaginatedPossessions", PossessionSerializer)
PaginatedAvailabilitySerializer = _page_of(
    "PaginatedAvailability", AvailabilitySerializer
)
PaginatedRelationsSerializer = _page_of("PaginatedRelations", WorkRelationSerializer)
PaginatedFranchisesSerializer = _page_of("PaginatedFranchises", FranchiseSerializer)
