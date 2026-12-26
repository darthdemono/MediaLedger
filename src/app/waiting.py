"""Waiting is automatic: caught up parks an entry, something new wakes it.

In progress -> Waiting  when you catch up and more is announced.
Waiting -> In progress  when something airs after you parked it.
A status you pick by hand stays until one of those two things happens.
"""

from datetime import timedelta

from django.apps import apps
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from simple_history.utils import bulk_update_with_history

from app.models import MediaTypes, Status
from events.models import Event, SentinelDatetime

# the order matters: a season that wakes takes its show with it
WAKEABLE = ("season", "tv", "anime", "manga", "comic", "book", "game", "movie")
DATE_ONLY_SLACK = timedelta(days=1)  # some releases carry a date and no time


def events_of(item):
    """Return the releases of an item; a show's releases are its seasons'."""
    if item.media_type == MediaTypes.TV.value:
        return Event.objects.filter(
            item__media_id=item.media_id,
            item__source=item.source,
            item__media_type=MediaTypes.SEASON.value,
            item__season_number__gt=0,
        )
    return Event.objects.filter(item=item)


def more_coming(item):
    """Return True when something is announced and not out, dated or not."""
    return events_of(item).filter(datetime__gt=timezone.now()).exists()


def caught_up(item, progress):
    """Return True when everything out is done and more is announced."""
    latest = (
        events_of(item)
        .filter(datetime__lte=timezone.now())
        .aggregate(latest=Max("content_number"))["latest"]
    )
    return latest is not None and progress >= latest and more_coming(item)


def parked_since(entry):
    """Return when the current spell of waiting began."""
    since = entry.created_at
    for status, when in entry.history.order_by("-history_date").values_list(
        "status", "history_date"
    ):
        if status != Status.WAITING.value:
            break
        since = when
    return since


def _new_status(entry):
    """Return the status a waiting entry should take now, or None to keep it."""
    fresh = (
        events_of(entry.item)
        .filter(
            datetime__lte=timezone.now(),
            datetime__gte=parked_since(entry) - DATE_ONLY_SLACK,
        )
        .exclude(datetime__year=SentinelDatetime.MIN_YEAR)
    )
    if entry.item.media_type == MediaTypes.TV.value:
        return Status.IN_PROGRESS.value if fresh.exists() else None
    numbered = fresh.exclude(content_number=None)
    if numbered.filter(content_number__gt=entry.progress).exists():
        return Status.IN_PROGRESS.value
    # a film or game that has now come out: ready to start, not started
    if not entry.progress and fresh.filter(content_number=None).exists():
        return Status.PLANNING.value
    return None


def wake():
    """Move waiting entries on when what they waited for is out; return the count."""
    woken = 0
    for name in WAKEABLE:
        model = apps.get_model("app", name)
        for entry in model.objects.filter(status=Status.WAITING.value).select_related(
            "item", "user"
        ):
            status = _new_status(entry)
            if status is None:
                continue
            entry.status = status
            bulk_update_with_history(
                [entry], model, fields=["status"], default_user=entry.user
            )
            if name == "season" and entry.related_tv.status != status:
                entry.related_tv.status = status
                bulk_update_with_history(
                    [entry.related_tv],
                    apps.get_model("app", "tv"),
                    fields=["status"],
                    default_user=entry.user,
                )
            if name == "tv":
                # open the season that just started
                done = entry.seasons.filter(status=Status.COMPLETED.value).aggregate(
                    last=Max("item__season_number")
                )["last"]
                entry._start_next_available_season(done)
            entry.create_user_message(
                _("%(title)s has something new and left Waiting."), level="info"
            )
            woken += 1
    return woken
