"""Two to-do views: what to rip, and what is new in franchises you follow."""

from datetime import timedelta

from django.utils import timezone

from catalog.models import Kind, Work
from ledger.models import Progress
from ownership.models import Availability, Possession
from relations.models import FranchiseMembership

RIPPABLE = (Kind.MOVIE, Kind.SHOW, Kind.ALBUM)


def rip_queue(user):
    """Return works you own on a disc that are not on any server yet."""
    on_server = Availability.objects.filter(user=user).values("work_id")
    rows = (
        Possession.objects.filter(
            user=user, disposed_on__isnull=True, work__kind__in=RIPPABLE
        )
        .exclude(work_id__in=on_server)
        .select_related("work")
        .order_by("work__title")
    )
    return list(rows)


def catch_up(user, *, today=None):
    """Return unseen works released lately or soon in franchises you follow.

    The window and media kinds are the user's catch-up choices.
    """
    today = today or timezone.localdate()
    days_back, days_ahead = user.catch_up_days_back, user.catch_up_days_ahead
    followed = FranchiseMembership.objects.filter(work__progress__user=user).values(
        "franchise"
    )
    known = Progress.objects.filter(user=user).values("work_id")
    works = Work.objects.all()
    if user.catch_up_kinds:
        works = works.filter(kind__in=user.catch_up_kinds)
    return list(
        works.filter(
            franchises__franchise__in=followed,
            first_release_date__gte=today - timedelta(days=days_back),
            first_release_date__lte=today + timedelta(days=days_ahead),
        )
        .exclude(pk__in=known)
        .distinct()
        .order_by("first_release_date", "title")
    )
