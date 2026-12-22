"""Online videos as Works: YouTube ids, oEmbed titles, channels as containers."""

import re
from urllib.parse import parse_qs, urlparse

import requests
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from catalog.models import ExternalId, Kind, Work
from ledger.models import Progress
from relations.models import Relation

OEMBED = "https://www.youtube.com/oembed"
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
TIMEOUT = 8
FEED = "https://www.youtube.com/feeds/videos.xml"
FEED_ID = re.compile(r"^[A-Za-z0-9_-]{10,64}$")
ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"


class VideoError(Exception):
    """The link is not a usable video link."""


def video_id(url):
    """Return the 11 character id from a YouTube link, or raise VideoError."""
    parts = urlparse(url.strip())
    if parts.scheme not in ("http", "https") or parts.hostname not in HOSTS:
        msg = "Only YouTube links are supported"
        raise VideoError(msg)
    if parts.hostname == "youtu.be":
        found = parts.path.lstrip("/")
    elif parts.path.startswith(("/shorts/", "/embed/", "/live/")):
        found = parts.path.split("/")[2] if parts.path.count("/") > 1 else ""
    else:
        found = (parse_qs(parts.query).get("v") or [""])[0]
    if not VIDEO_ID.match(found):
        msg = "No video id in that link"
        raise VideoError(msg)
    return found


def oembed(vid):
    """Fetch title and channel for a video id (fixed host, so no SSRF)."""
    watch = f"https://www.youtube.com/watch?v={vid}"
    resp = requests.get(
        OEMBED, params={"url": watch, "format": "json"}, timeout=TIMEOUT
    )
    resp.raise_for_status()
    return resp.json()


def _channel(info):
    name = info.get("author_name", "").strip()
    link = info.get("author_url", "")
    if not name:
        return None
    ref = urlparse(link).path.strip("/") or name
    found = ExternalId.objects.filter(namespace="youtube_channel", value=ref).first()
    if found:
        return found.work
    work = Work.objects.create(kind=Kind.VIDEO, title=name, facets=["channel"])
    ExternalId.objects.create(work=work, namespace="youtube_channel", value=ref)
    return work


def _work(vid, fetch):
    """Find the video, or create it and link it to its channel."""
    found = ExternalId.objects.filter(namespace="youtube", value=vid).first()
    if found:
        work = found.work
    else:
        info = fetch(vid)
        work = Work.objects.create(
            kind=Kind.VIDEO,
            title=info.get("title") or vid,
            image=info.get("thumbnail_url", ""),
            facets=["online"],
        )
        ExternalId.objects.create(work=work, namespace="youtube", value=vid)
        channel = _channel(info)
        if channel:
            Relation.objects.get_or_create(
                from_work=channel,
                to_work=work,
                type=Relation.Type.CONTAINS,
                defaults={"source": "youtube"},
            )
    return work


def work_from_history(vid, row):
    """Make the video from a Takeout row, without asking YouTube."""
    channel = (row.get("subtitles") or [{}])[0]
    info = {
        "title": str(row.get("title", "")).removeprefix("Watched ")[:200],
        "author_name": channel.get("name", ""),
        "author_url": channel.get("url", ""),
    }
    return _work(vid, lambda _: info)


def feed_ref(url):
    """Return ("playlist"|"channel", id) for a playlist or channel link, else None."""
    parts = urlparse(url.strip())
    if parts.scheme not in ("http", "https") or parts.hostname not in HOSTS:
        return None
    query = parse_qs(parts.query)
    listed = (query.get("list") or [""])[0]
    if parts.path == "/playlist" and FEED_ID.match(listed):
        return "playlist", listed
    head, _, rest = parts.path.lstrip("/").partition("/")
    if head == "channel" and FEED_ID.match(rest.split("/")[0]):
        return "channel", rest.split("/")[0]
    return None


def feed(kind, ident):
    """Fetch the public Atom feed of a playlist or channel (fixed host, no key)."""
    resp = requests.get(FEED, params={f"{kind}_id": ident}, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.content


def add_feed(user, url, fetch=feed):
    """Add a playlist or channel with its latest videos (the feed holds up to 15).

    Adding the same link again picks up new videos. Returns the container work.
    """
    ref = feed_ref(url)
    if ref is None:
        msg = "Not a playlist or channel link"
        raise VideoError(msg)
    kind, ident = ref
    try:
        root = ElementTree.fromstring(fetch(kind, ident))
    except (ElementTree.ParseError, DefusedXmlException) as e:
        msg = "YouTube sent no readable feed"
        raise VideoError(msg) from e
    title = root.findtext(f"{ATOM}title") or ident
    author = root.findtext(f"{ATOM}author/{ATOM}name") or ""
    namespace = f"youtube_{kind}"
    found = ExternalId.objects.filter(namespace=namespace, value=ident).first()
    if found:
        container = found.work
    else:
        container = Work.objects.create(kind=Kind.VIDEO, title=title, facets=[kind])
        ExternalId.objects.create(work=container, namespace=namespace, value=ident)
    for entry in root.iter(f"{ATOM}entry"):
        vid = entry.findtext(f"{YT}videoId") or ""
        if not VIDEO_ID.match(vid):
            continue
        info = {
            "title": entry.findtext(f"{ATOM}title"),
            "author_name": entry.findtext(f"{ATOM}author/{ATOM}name") or author,
            "author_url": entry.findtext(f"{ATOM}author/{ATOM}uri") or "",
            "thumbnail_url": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
        }
        work = _work(vid, lambda _, info=info: info)
        Relation.objects.get_or_create(
            from_work=container,
            to_work=work,
            type=Relation.Type.CONTAINS,
            defaults={"source": "youtube"},
        )
        Progress.objects.get_or_create(
            user=user, work=work, mode="default", defaults={"status": "Planning"}
        )
    return container


def add_video(user, url, fetch=oembed):
    """Add (or find) the video, link it to its channel, plan it. Idempotent."""
    work = _work(video_id(url), fetch)
    Progress.objects.get_or_create(
        user=user, work=work, mode="default", defaults={"status": "Planning"}
    )
    return work
