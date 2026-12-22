"""Exports in the file formats other services import."""

import csv
import io
from itertools import groupby
from xml.etree import ElementTree as ET

from django.utils import timezone

from app.models import Anime, Manga, Movie, Sources, Status

MAL_STATUS = {
    Status.COMPLETED: "Completed",
    Status.RETIRED: "Completed",
    Status.IN_PROGRESS: "Watching",
    Status.ENDLESS: "Watching",
    Status.ACTIVE: "Watching",
    Status.PAUSED: "On-Hold",
    Status.LAPSED: "On-Hold",
    Status.DROPPED: "Dropped",
    Status.PLANNING: "Plan to Watch",
    Status.BACKLOG: "Plan to Watch",
    Status.WISHLIST: "Plan to Watch",
}


def _day(moment, empty=""):
    return timezone.localtime(moment).date().isoformat() if moment else empty


def letterboxd_csv(user):
    """Return the finished movie watches as a Letterboxd import CSV."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["tmdbID", "Title", "Rating10", "WatchedDate", "Rewatch", "Review"])
    watches = (
        Movie.objects.filter(user=user, status=Status.COMPLETED)
        .select_related("item")
        .order_by("item_id", "end_date", "created_at")
    )
    for _, group in groupby(watches, key=lambda m: m.item_id):
        for number, movie in enumerate(group):
            item = movie.item
            writer.writerow(
                [
                    item.media_id if item.source == Sources.TMDB else "",
                    item.title,
                    # Letterboxd's Rating10 is a whole number from 1
                    max(1, round(movie.score)) if movie.score is not None else "",
                    _day(movie.end_date),
                    "Yes" if number else "",
                    movie.notes,
                ]
            )
    return out.getvalue()


def mal_xml(user, kind):
    """Return the MyAnimeList list XML for "anime" or "manga" (AniList reads it too).

    Only entries tracked against MyAnimeList ids can be matched there.
    """
    anime = kind == "anime"
    model = Anime if anime else Manga
    root = ET.Element("myanimelist")

    def add(parent, tag, value):
        ET.SubElement(parent, tag).text = str(value)

    add(ET.SubElement(root, "myinfo"), "user_export_type", 1 if anime else 2)
    entries = (
        model.objects.filter(
            user=user, item__source=Sources.MAL, status__in=list(MAL_STATUS)
        )
        .select_related("item")
        .order_by("item_id", "created_at")
    )
    for _, group in groupby(entries, key=lambda m: m.item_id):
        rows = list(group)
        latest = rows[-1]
        status = MAL_STATUS[latest.status]
        if not anime:
            status = status.replace("Watch", "Read")
        repeats = sum(row.status == Status.COMPLETED for row in rows[:-1])
        node = ET.SubElement(root, kind)
        add(
            node,
            "series_animedb_id" if anime else "manga_mangadb_id",
            latest.item.media_id,
        )
        add(
            node,
            "my_watched_episodes" if anime else "my_read_chapters",
            latest.progress,
        )
        add(node, "my_start_date", _day(latest.start_date, "0000-00-00"))
        add(node, "my_finish_date", _day(latest.end_date, "0000-00-00"))
        add(node, "my_score", round(latest.score or 0))
        add(node, "my_status", status)
        add(node, "my_times_watched" if anime else "my_times_read", repeats)
        add(node, "my_comments", latest.notes)
        add(node, "update_on_import", 1)
    return ET.tostring(root, encoding="unicode", xml_declaration=True)
