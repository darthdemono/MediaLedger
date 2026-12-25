"""What the home page answers first: what is behind and what airs this week."""

from datetime import timedelta

from django.apps import apps
from django.utils import timezone

from app.models import ONGOING_STATUSES, MediaTypes
from events.models import Event, SentinelDatetime

WEEK = 7
ROWS = 12


def up_next(user):
    """List followed shows with unwatched aired episodes, latest air first.

    A show you are waiting on turns up here by itself once something new is out.
    """
    now = timezone.now()
    enabled = user.get_enabled_media_types()
    rows = []
    for media_type, wanted in (
        (MediaTypes.SEASON.value, MediaTypes.TV.value),
        (MediaTypes.ANIME.value, MediaTypes.ANIME.value),
    ):
        if wanted not in enabled:
            continue
        model = apps.get_model("app", media_type)
        watching = model.objects.filter(
            user=user, status__in=ONGOING_STATUSES
        ).select_related("item")
        for media in watching:
            behind = list(
                Event.objects.filter(
                    item=media.item,
                    content_number__gt=media.progress,
                    datetime__lte=now,
                )
                .exclude(datetime__year=SentinelDatetime.MAX_YEAR)
                .order_by("content_number")
                .values_list("content_number", "datetime")
            )
            if behind:
                rows.append(
                    {
                        "item": media.item,
                        "next": behind[0][0],
                        "behind": len(behind),
                        "latest": behind[-1][1],
                    }
                )
    rows.sort(key=lambda row: row["latest"], reverse=True)
    return rows[:ROWS]


def airing(user):
    """Tracked releases in the next seven days."""
    today = timezone.localdate()
    events = Event.objects.get_user_events(user, today, today + timedelta(days=WEEK))
    return list(events)[:ROWS]
