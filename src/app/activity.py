"""The one activity read model: Journal, work history and Home all read it."""

from datetime import datetime, time, timedelta

from django.utils import timezone

from app import history_processor
from ledger import events_feed
from listens import journal as music_journal

HOME_DAYS = 30


def _day_start(moment):
    """Return local midnight of the day a moment falls on."""
    day = timezone.localdate(moment)
    return timezone.make_aware(datetime.combine(day, time.min))


def feed(user, start=None, end=None, limit=20, cursor=None):
    """Return (entries, index rows, has_next) for one page, newest first.

    Listens are one entry per day. Page edges are snapped to whole days so a
    day's rollup appears on exactly one page.
    """
    rows, has_next = history_processor.get_journal_page(
        user, start, end, limit=limit, cursor=cursor
    )
    entries = history_processor.build_journal_entries(rows, user)
    upper = _day_start(cursor[0]) if cursor is not None else None
    lower = _day_start(rows[-1][0]) if has_next and rows else start
    entries += events_feed.entries(user, lower, upper)
    return music_journal.merge(entries, user, lower, upper), rows, has_next


def recent(user, limit=5):
    """Return the latest entries for Home (listens from the last month only)."""
    rows, _ = history_processor.get_journal_page(user, limit=limit)
    entries = history_processor.build_journal_entries(rows, user)
    since = _day_start(timezone.now() - timedelta(days=HOME_DAYS))
    entries += events_feed.entries(user, since)
    return music_journal.merge(entries, user, since)[:limit]


def work_history(user, medias, media_type):
    """Return the timeline of every tracked instance of one work."""
    total = len(medias)
    timeline = []
    for index, media in enumerate(medias, start=1):
        if history := media.history.all():
            timeline.extend(
                history_processor.process_history_entries(
                    history, media_type, total - index + 1, user
                )
            )
    return timeline
