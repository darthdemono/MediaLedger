"""Turn a finished live game session into playtime on the game you track."""

import re

from app.models import Game, Status
from listens.models import NowPlaying

MIN_SECONDS = 60
MAX_SECONDS = 24 * 3600


SUBTITLE = re.compile(r":| - ")


def _squash(title):
    return re.sub(r"[\W_]", "", (title or "").casefold())


def _key(title):
    """Compare titles without the edition or punctuation."""
    return _squash(SUBTITLE.split(title or "")[0])


def tracked(user, title):
    """Return the game you track under a name a launcher or presence reports.

    Launchers cut the edition or the colon ("Bloodborne", "Mass Effect Andromeda").
    The whole name wins; the part before the subtitle counts only when one side
    has no subtitle, so two games of one series never stand in for each other.
    """
    whole, short = _squash(title), _key(title)
    if not whole:
        return None
    plain = not SUBTITLE.search(title)
    exact, close_enough = [], []
    for game in Game.objects.filter(user=user).select_related("item"):
        names = [n for n in (game.item.title, game.item.custom_title) if n]
        if whole in map(_squash, names):
            exact.append(game)
        elif any(_key(n) == short and (plain or not SUBTITLE.search(n)) for n in names):
            close_enough.append(game)
    found = exact or close_enough
    if not found:
        return None
    return max(
        found, key=lambda g: (g.status == Status.IN_PROGRESS.value, g.created_at)
    )


def display(user, title):
    """Return your name for a reported title, or the title as it came."""
    game = tracked(user, title) if title else None
    return (game.item.custom_title or game.item.title) if game else title


def close_stale(user, source, quiet):
    """Close sessions silent since before quiet; return when source's one ended."""
    ended = None
    rows = NowPlaying.objects.filter(user=user, client="game", updated_at__lt=quiet)
    for row in rows:
        end = close(row)
        ended = end if row.source == source else ended
    return ended


def close(row, end=None):
    """End a session: remove its row and add its minutes to the tracked game.

    Without an end time the last heartbeat counts. Returns that end time.
    """
    end = end or row.updated_at
    deleted, _ = NowPlaying.objects.filter(
        pk=row.pk, updated_at=row.updated_at
    ).delete()
    seconds = min((end - row.started_at).total_seconds(), MAX_SECONDS)
    key = _key(row.track)
    if not deleted or seconds < MIN_SECONDS or not key:
        return end
    others = NowPlaying.objects.filter(user=row.user, client=row.client)
    if any(_key(other.track) == key for other in others):
        return end  # a second source still reports it and will count it
    if game := tracked(row.user, row.track):
        game.progress += round(seconds / 60)
        game._history_user = row.user  # the journal lists only your own rows
        game.save()
    return end
