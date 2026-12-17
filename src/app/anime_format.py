"""Tell anime shows from films and specials, for the Anime list filter."""

import logging

from app.models import Item, MediaTypes, Sources

logger = logging.getLogger(__name__)

KINDS = [("show", "Shows"), ("movie", "Movies"), ("other", "OVA and specials")]
SHOW_FORMATS = {"", "anime", "tv"}


def kind(media_format):
    """Return show, movie or other for a provider format such as "Movie" or "OVA"."""
    value = (media_format or "").strip().lower()
    if value in SHOW_FORMATS:
        return "show"
    return "movie" if value == "movie" else "other"


def kind_q(wanted):
    """Return a Q that selects anime of one kind through their item."""
    from django.db.models import Q  # noqa: PLC0415

    shows = Q(item__format__in=["", "Anime", "TV"])
    movies = Q(item__format__iexact="Movie")
    return {"show": shows, "movie": movies, "other": ~shows & ~movies}[wanted]


def fill(limit=None):
    """Store the MAL format of anime items that lack one; return how many got it."""
    from app import providers  # noqa: PLC0415

    todo = Item.objects.filter(
        media_type=MediaTypes.ANIME.value, source=Sources.MAL.value, format=""
    )
    done = 0
    for item in todo[:limit]:
        try:
            meta = providers.services.get_media_metadata("anime", item.media_id, "mal")
        except Exception:  # noqa: BLE001
            logger.warning("No MAL format for %s", item.title)  # keep going
            continue
        found = (meta.get("details") or {}).get("format")
        if found:
            item.format = found
            item.save(update_fields=["format"])
            done += 1
    return done
