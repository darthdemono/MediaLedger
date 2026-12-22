"""Episodes of one anime entry, with your rating and comment on each."""

import logging
from decimal import Decimal, InvalidOperation

import requests
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from app import formatters
from app.forms import stored_score
from app.models import Anime, AnimeEpisode, Item, MediaTypes, Sources
from app.providers import services

logger = logging.getLogger(__name__)

PAGE = 100  # Jikan's page size
URL = "https://api.jikan.moe/v4/anime/{}/episodes"
DAY = 86400


def fetch(mal_id, page):
    """Return {number: episode} from Jikan, empty when it cannot be reached."""
    key = f"jikan_episodes_{mal_id}_{page}"
    found = cache.get(key)
    if found is None:
        try:
            response = requests.get(
                URL.format(mal_id), params={"page": page}, timeout=8
            )
            response.raise_for_status()
            found = {
                row["mal_id"]: {
                    "title": row.get("title") or "",
                    "aired": (row.get("aired") or "")[:10],
                    "filler": row.get("filler"),
                    "recap": row.get("recap"),
                }
                for row in response.json()["data"]
            }
        except (requests.RequestException, ValueError, KeyError):
            logger.warning("No episode list for MAL anime %s", mal_id)
            cache.set(key, {}, 600)
            return {}
        cache.set(key, found, DAY)
    return found


def _total(item):
    try:
        meta = services.get_media_metadata("anime", item.media_id, item.source)
    except (services.ProviderAPIError, requests.RequestException):
        return 0
    return meta.get("max_progress") or 0


def _panel(request, item):
    raw = request.GET.get("page", request.POST.get("page", "1"))
    page = max(int(raw), 1) if raw.isdigit() else 1
    details = fetch(item.media_id, page) if item.source == Sources.MAL.value else {}
    first = (page - 1) * PAGE + 1
    total = _total(item)
    numbers = set(range(first, min(total, page * PAGE) + 1)) | set(details)
    mine = {
        e.number: e for e in AnimeEpisode.objects.filter(user=request.user, item=item)
    }
    tracked = Anime.objects.filter(user=request.user, item=item).first()
    watched = tracked.progress if tracked else 0
    scale = request.user.rating_scale
    rows = [
        {
            "number": n,
            **details.get(n, {}),
            "watched": n <= watched,
            "mine": mine.get(n),
            "shown": formatters.display(mine[n].score, scale)
            if n in mine and mine[n].score is not None
            else "",
        }
        for n in sorted(numbers)
    ]
    context = {
        "item": item,
        "rows": rows,
        "page": page,
        "has_next": total > page * PAGE or len(details) == PAGE,
        "score_scale": scale if formatters.converts(scale) else "",
    }
    return render(request, "app/components/anime_episodes.html", context)


def _item(item_id):
    return get_object_or_404(Item, pk=item_id, media_type=MediaTypes.ANIME.value)


@login_required
def panel(request, item_id):
    """List the episodes of one anime."""
    return _panel(request, _item(item_id))


@login_required
@require_POST
def save(request, item_id):
    """Rate or comment one episode. Emptying both removes the record."""
    item = _item(item_id)
    number = request.POST.get("number", "")
    if number.isdigit():
        data = stored_score(request.POST)
        try:
            score = Decimal(data.get("score") or "")
        except InvalidOperation:
            score = None
        if score is not None and not 0 <= score <= 10:  # noqa: PLR2004
            score = None
        notes = request.POST.get("notes", "").strip()
        key = {"user": request.user, "item": item, "number": int(number)}
        if score is None and not notes:
            AnimeEpisode.objects.filter(**key).delete()
        else:
            AnimeEpisode.objects.update_or_create(
                **key, defaults={"score": score, "notes": notes}
            )
    return _panel(request, item)
