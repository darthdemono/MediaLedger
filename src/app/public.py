"""The public side: a home, music and a machine-readable summary per user.

Everything here follows profile_private: a private profile is a 404 for anyone but
its owner. A public profile exposes only what these pages print.
"""

import json
from itertools import chain

from django.apps import apps
from django.contrib.auth.decorators import login_not_required
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from app import config, overview, platforms
from app.models import Game, GameRecord, MediaTypes
from listens import live
from listens import stats as listen_stats
from ownership.models import Entitlement
from users.models import User

RECENT = 12


def _profile(request, username):
    user = get_object_or_404(User, username=username)
    if user.profile_private and request.user != user:
        raise Http404
    return user


def _recent(user):
    """Return the newest tracked items across the enabled media types."""
    rows = []
    for media_type in user.get_enabled_media_types():
        if media_type in (MediaTypes.SEASON.value, MediaTypes.EPISODE.value):
            continue
        model = apps.get_model("app", media_type)
        mine = model.objects.filter(user=user)
        if media_type == MediaTypes.GAME.value:
            mine = mine.filter(hidden=False)
        rows.append(mine.select_related("item").order_by("-created_at")[:6])
    merged = sorted(chain(*rows), key=lambda m: m.created_at, reverse=True)
    return merged[:RECENT]


def _music(user):
    qs = listen_stats.listens(user, listen_stats.since_period("month"))
    return {
        "listens": qs.count(),
        "hours": listen_stats.hours(qs),
        "artists": listen_stats.top_artists(qs, 5),
        "tracks": listen_stats.top_tracks(qs, 5),
    }


def _ld(user, music, recent, url):
    """Return schema.org ProfilePage JSON-LD for search engines and LLM crawlers."""
    return json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "ProfilePage",
            "mainEntity": {
                "@type": "Person",
                "name": user.username,
                "url": url,
                "interactionStatistic": {
                    "@type": "InteractionCounter",
                    "interactionType": "https://schema.org/ListenAction",
                    "userInteractionCount": music["listens"],
                },
            },
            "hasPart": [
                {
                    "@type": "CreativeWork",
                    "name": m.item.title,
                    "genre": m.item.media_type,
                }
                for m in recent
            ],
        }
    ).replace("</", "<\\/")


@login_not_required
@require_GET
def home(request, username):
    """Public home: playing now, recent activity, music this month and the lists."""
    user = _profile(request, username)
    music = _music(user)
    recent = _recent(user)
    types = [
        t for t in user.get_enabled_media_types() if t not in ("season", "episode")
    ]
    return render(
        request,
        "app/public_home.html",
        {
            "target_user": user,
            "media_type": types[0] if types else MediaTypes.MOVIE.value,
            "playing": live.items(user),
            "recent": recent,
            "music": music,
            "media_types": types,
            "ld": _ld(user, music, recent, request.build_absolute_uri()),
        },
    )


@login_not_required
@require_GET
def journal(request, username):
    """Public Journal: the same overview, for a public profile."""
    user = _profile(request, username)
    period = request.GET.get("period", "month")
    context = overview.build(user, period if period in overview.KEYS else "month")
    return render(
        request,
        "app/journal_overview.html",
        {**context, "target_user": user, "public": True, "media_type": "movie"},
    )


@login_not_required
@require_GET
def library(request, username):
    """Public library: what is owned, minus the entries and stores you hid."""
    user = _profile(request, username)
    rows = Entitlement.objects.filter(user=user, hidden=False).select_related("work")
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
            "media_type": "movie",
            "kinds": [],
            "q": "",
            "mode": "",
            "kind": "",
            "n_addons": 0,
        },
    )


PUBLIC_KINDS = ["playthrough", "review", "system", "account"]


def _highlights(user, game_ids):
    """Return {item_id: [[name, value], ...]} from each game's account records."""
    found = {}
    rows = GameRecord.objects.filter(
        user=user, item_id__in=game_ids, kind="account"
    ).order_by("-updated_at")
    for rec in rows:
        shown = [[n, v] for n, v in rec.fields if str(v).strip()][:4]
        found.setdefault(rec.item_id, []).extend(shown)
    return {k: v[:4] for k, v in found.items()}


@login_not_required
@require_GET
def games(request, username):
    """Public game list: cover, status, systems and the account details you set."""
    user = _profile(request, username)
    rows = Game.objects.filter(user=user, hidden=False).select_related("item")
    choice = request.GET.get("os")
    if choice is None:
        choice = user.public_os_filter
    if choice in platforms.OS_LABEL:
        rows = rows.filter(item__oses__contains=f",{choice},")
    status = request.GET.get("status", "")
    if status:
        rows = rows.filter(status=status)
    query = request.GET.get("q", "").strip()
    if query:
        rows = rows.filter(item__title__icontains=query)
    rows = list(rows.order_by("item__title"))
    notes = _highlights(user, [g.item_id for g in rows])
    cards = [
        {
            "game": g,
            "oses": [
                platforms.OS_LABEL[k]
                for k in g.item.oses.strip(",").split(",")
                if k in platforms.OS_LABEL
            ],
            "facts": notes.get(g.item_id, []),
        }
        for g in rows
    ]
    return render(
        request,
        "app/public_games.html",
        {
            "target_user": user,
            "cards": cards,
            "os": choice if choice in platforms.OS_LABEL else "",
            "os_choices": platforms.OS_CHOICES,
            "status": status,
            "statuses": config.statuses_for(MediaTypes.GAME.value),
            "q": query,
            "media_type": MediaTypes.GAME.value,
        },
    )


@login_not_required
@require_GET
def game(request, username, item_id):
    """One public game: your status, systems and every public record."""
    user = _profile(request, username)
    entry = get_object_or_404(
        Game.objects.select_related("item"), user=user, item_id=item_id, hidden=False
    )
    records = GameRecord.objects.filter(
        user=user, item_id=item_id, kind__in=PUBLIC_KINDS
    )
    oses = [
        platforms.OS_LABEL[k]
        for k in entry.item.oses.strip(",").split(",")
        if k in platforms.OS_LABEL
    ]
    ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "VideoGame",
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
            "media_type": MediaTypes.GAME.value,
        },
    )


@login_not_required
@require_GET
def music(request, username):
    """Public music: this month's top artists and tracks, recent listens."""
    user = _profile(request, username)
    period = request.GET.get("period", "month")
    qs = listen_stats.listens(user, listen_stats.since_period(period))
    return render(
        request,
        "app/public_music.html",
        {
            "target_user": user,
            "media_type": MediaTypes.MOVIE.value,
            "period": period,
            "periods": ["week", "month", "year", "all"],
            "listens": qs.count(),
            "hours": listen_stats.hours(qs),
            "artists": listen_stats.top_artists(qs, 15),
            "tracks": listen_stats.top_tracks(qs, 15),
            "recent": list(qs.order_by("-listened_at")[:20]),
        },
    )
