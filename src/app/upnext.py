"""What the home page answers first: what is behind and what airs this week."""

from collections import defaultdict
from datetime import timedelta

from django.apps import apps
from django.utils import timezone

from app.models import ONGOING_STATUSES, MediaTypes
from events.models import Event, SentinelDatetime
from ownership import standing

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
        if media_type == MediaTypes.SEASON.value:
            watching = watching.prefetch_related("episodes__item")  # for progress
        # one row per title: the newest entry is the pass you are on
        watching = list(
            {m.item_id: m for m in watching.order_by("created_at")}.values()
        )
        aired = defaultdict(list)  # one query for every followed show
        for item_id, number, when in (
            Event.objects.filter(
                item__in=[media.item_id for media in watching], datetime__lte=now
            )
            .exclude(datetime__year=SentinelDatetime.MAX_YEAR)
            .order_by("content_number")
            .values_list("item_id", "content_number", "datetime")
        ):
            if number is not None:
                aired[item_id].append((number, when))
        for media in watching:
            behind = [e for e in aired[media.item_id] if e[0] > media.progress]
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
    rows = rows[:ROWS]
    held = standing.on_hand_by_item(user, [row["item"] for row in rows])
    for row in rows:
        row["held"] = held.get(row["item"].pk, "")
    return rows


def airing(user):
    """Tracked releases in the next seven days."""
    today = timezone.localdate()
    events = Event.objects.get_user_events(user, today, today + timedelta(days=WEEK))
    return list(events)[:ROWS]
