"""The public side: a home, music and a machine-readable summary per user.

Everything here follows profile_private: a private profile is a 404 for anyone but
its owner. A public profile exposes only what these pages print, less the sections
and fields the owner switched off (social.privacy.publishes).
"""

import json
from itertools import chain

from django.apps import apps
from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.db.models import Count
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from app import overview, platforms
from app.models import BasicMedia, GameRecord, Item, MediaTypes, Status
from listens import live
from listens import stats as listen_stats
from listens.views import _bars
from ownership.models import Entitlement
from social import privacy
from users.models import User

RECENT = 12


def _profile(request, username, section):
    user = get_object_or_404(User, username=username)
    if user.profile_private and request.user != user:
        raise Http404
    if not privacy.publishes(user, section, request.user):
        raise Http404
    return user


def _recent(user, viewer, status=None, limit=RECENT):
    """Return the newest tracked items across the enabled media types."""
    hidden = privacy.item_q(privacy.hidden_works(user, viewer))
    rows = []
    for media_type in user.get_enabled_media_types():
        if media_type in (MediaTypes.SEASON.value, MediaTypes.EPISODE.value):
            continue
        section = "game" if media_type == MediaTypes.GAME.value else "media"
        if not privacy.publishes(user, section, viewer):
            continue
        model = apps.get_model("app", media_type)
        mine = model.objects.filter(user=user)
        if media_type == MediaTypes.GAME.value:
            mine = mine.filter(hidden=False)
        mine = mine.exclude(hidden)
        if status:
            mine = mine.filter(status=status)
        found = list(mine.select_related("item").order_by("-created_at")[:limit])
        BasicMedia.objects.annotate_max_progress(found, media_type)
        rows.append(found)
    merged = sorted(chain(*rows), key=lambda m: m.created_at, reverse=True)
    merged = merged[:limit]
    privacy.blank_words(user, viewer, merged)
    return merged


def _preview(request, recent):
    """Return the absolute address of the newest cover, for link previews."""
    for media in recent:
        if media.item.image != settings.IMG_NONE:
            return request.build_absolute_uri(media.item.image)
    return ""


def _music(user, viewer):
    if not privacy.publishes(user, "music", viewer):
        return {"listens": 0, "hours": 0, "artists": [], "tracks": [], "releases": []}
    qs = privacy.public_listens(
        user, viewer, listen_stats.listens(user, listen_stats.since_period("month"))
    )
    return {
        "listens": qs.count(),
        "hours": listen_stats.hours(qs),
        "artists": _bars(listen_stats.top_artists(qs, 5)),
        "tracks": _bars(listen_stats.top_tracks(qs, 5)),
        "releases": _bars(listen_stats.top_releases(qs, 5)),
    }


SCHEMA_TYPES = {
    "movie": "Movie",
    "tv": "TVSeries",
    "anime": "TVSeries",
    "game": "VideoGame",
    "book": "Book",
    "manga": "Book",
    "comic": "Book",
}


def _ld(user, music, recent, url):
    """Return schema.org ProfilePage JSON-LD for search engines and LLM crawlers."""
    person = {"@type": "Person", "name": user.username, "url": url}
    if privacy.publishes(user, "music"):
        person["interactionStatistic"] = {
            "@type": "InteractionCounter",
            "interactionType": "https://schema.org/ListenAction",
            "userInteractionCount": music["listens"],
        }
    return json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "ProfilePage",
            "mainEntity": person,
            "hasPart": [
                {
                    "@type": SCHEMA_TYPES.get(m.item.media_type, "CreativeWork"),
                    "name": m.item.title,
                }
                for m in recent
            ]
            + [
                {
                    "@type": "MusicRecording",
                    "name": t["track"],
                    "byArtist": {"@type": "MusicGroup", "name": t["artist"]},
                }
                for t in music["tracks"]
            ],
        }
    ).replace("</", "<\\/")


@login_not_required
@require_GET
def home(request, username):
    """Public home: playing now, recent activity, music this month and the lists."""
    user = _profile(request, username, "home")
    music = _music(user, request.user)
    recent = _recent(user, request.user)
    types = [
        t for t in user.get_enabled_media_types() if t not in ("season", "episode")
    ]
    sections = {"music": "music", "game": "game"}
    playing = [
        i
        for i in live.items(user)
        if privacy.publishes(user, sections.get(i["kind"], "media"), request.user)
    ]
    if request.user != user:
        _public_art(user, playing)
    return render(
        request,
        "app/public_home.html",
        {
            "target_user": user,
            "media_type": types[0] if types else MediaTypes.MOVIE.value,
            "playing": privacy.public_playing(user, request.user, playing),
            "show_music": privacy.publishes(user, "music", request.user),
            "preview": _preview(request, recent),
            "recent": recent,
            "in_progress": _recent(user, request.user, Status.IN_PROGRESS.value),
            "owner": user,
            "music": music,
            "media_types": types,
            "ld": _ld(user, music, recent, request.build_absolute_uri()),
        },
    )


def _public_art(user, items):
    """Point now-playing art where a visitor can load it, else show the letter."""
    for item in items:
        art = item.get("art") or ""
        if art.startswith("/ml/now/art/cover/"):
            release = art.rsplit("/", 1)[-1]
            item["art"] = reverse("ml_cover", args=[user.username, release])
        elif not art.startswith(("https://", "http://")):
            item["art"] = ""


def _line(text):
    """Keep a title on one line, so it cannot forge a heading in llms.txt."""
    return " ".join(str(text).split())


@login_not_required
@require_GET
def llms_txt(request, username):
    """llms.txt for a public profile: the same data the public home prints."""
    user = _profile(request, username, "llms")
    music = _music(user, request.user)

    def shown(key):
        return privacy.publishes(user, key, request.user)

    def page(label, name):
        url = request.build_absolute_uri(reverse(name, args=[user.username]))
        return f"- [{label}]({url})"

    pages = [("Home", "home"), ("Journal", "journal"), ("Library", "library")]
    pages.append(("Music", "music"))

    lines = [
        f"# {user.username} on MediaLedger",
        "",
        "> What they watch, play, read and listen to.",
        "",
        "## Pages",
        *(
            page(label, f"public_{key}")
            for label, key in pages
            if shown(key) and (key != "library" or shown("holdings"))
        ),
        "",
        "## Recently tracked",
        *(
            f"- {_line(m.item.title)} ({m.item.media_type}, {m.status})"
            for m in _recent(user, request.user)
        ),
    ]
    if shown("music"):
        lines += [
            "",
            "## Music, last 30 days",
            f"{music['listens']} listens, {music['hours']} hours.",
            *(
                f"- {_line(t['track'])} by {_line(t['artist'])}"
                for t in music["tracks"]
            ),
        ]
    return HttpResponse(
        "\n".join(lines) + "\n", content_type="text/plain; charset=utf-8"
    )


@login_not_required
@require_GET
def journal(request, username):
    """Public Journal: the same overview, for a public profile."""
    user = _profile(request, username, "journal")
    period = request.GET.get("period", "month")
    context = overview.build(
        user,
        period if period in overview.KEYS else "month",
        off={
            key
            for key in ("game", "media", "music")
            if not privacy.publishes(user, key, request.user)
        },
    )
    hidden = set(
        Item.objects.filter(
            privacy.item_q(privacy.hidden_works(user, request.user), prefix="")
        ).values_list("id", flat=True)
    )
    context["top_games"] = [g for g in context["top_games"] if g.item_id not in hidden]
    return render(
        request,
        "app/journal_overview.html",
        {**context, "target_user": user, "public": True},
    )


@login_not_required
@require_GET
def library(request, username):
    """Public library: what is owned, minus the entries and stores you hid."""
    user = _profile(request, username, "library")
    if not privacy.publishes(user, "holdings", request.user):
        raise Http404
    rows = (
        Entitlement.objects.filter(user=user, hidden=False)
        .exclude(work_id__in=privacy.hidden_works(user, request.user, "holding"))
        .select_related("work")
    )
    store = request.GET.get("store", "")
    chips = sorted(
        dict(
            rows.values_list("store").annotate(n=Count("id")).order_by("store")
        ).items()
    )
    total = sum(n for _s, n in chips)
    if store:
        rows = rows.filter(store=store)
    return render(
        request,
        "ledger/library.html",
        {
            "rows": rows.order_by("work__title"),
            "chips": chips,
            "total": total,
            "store": store,
            "public": True,
            "target_user": user,
            "kinds": [],
            "q": "",
            "mode": "",
            "kind": "",
            "n_addons": 0,
        },
    )


PUBLIC_KINDS = ["playthrough", "review", "system", "account"]


@login_not_required
@require_GET
def game(request, username, item_id):
    """One public title: your status, notes and, for a game, every public record."""
    item = get_object_or_404(Item, pk=item_id)
    is_game = item.media_type == MediaTypes.GAME.value
    user = _profile(request, username, "game" if is_game else "media")
    rows = (
        apps.get_model("app", item.media_type)
        .objects.select_related("item")
        .filter(item_id=item_id)
    )
    if item.media_type == MediaTypes.EPISODE.value:
        raise Http404
    rows = rows.filter(user=user)
    if is_game and request.user != user:
        rows = rows.filter(hidden=False)
    rows = rows.exclude(privacy.item_q(privacy.hidden_works(user, request.user)))
    entry = rows.order_by("-created_at").first()
    if entry is None:
        raise Http404
    records = GameRecord.objects.filter(
        user=user, item_id=item_id, kind__in=PUBLIC_KINDS
    )
    if not privacy.publishes(user, "holdings", request.user):
        records = records.exclude(kind="account")
    words = privacy.hidden_works(user, request.user, "review")
    if (
        not privacy.publishes(user, "notes", request.user)
        or Item.objects.filter(privacy.item_q(words, prefix=""), pk=item_id).exists()
    ):
        records = records.none()
    privacy.blank_words(user, request.user, [entry])
    oses = [
        platforms.OS_LABEL[k]
        for k in entry.item.oses.strip(",").split(",")
        if k in platforms.OS_LABEL
    ]
    ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": SCHEMA_TYPES.get(item.media_type, "CreativeWork"),
            "name": entry.item.title,
            "image": entry.item.image,
            "gamePlatform": oses,
            "author": {"@type": "Person", "name": user.username},
        }
    ).replace("</", "<\\/")
    return render(
        request,
        "app/public_game.html",
        {
            "target_user": user,
            "entry": entry,
            "records": records,
            "oses": oses,
            "ld": ld,
            "show_dates": privacy.publishes(user, "dates", request.user),
            "media_type": item.media_type,
        },
    )
