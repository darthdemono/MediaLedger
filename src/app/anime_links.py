"""Put an anime entry under another: as a season or as a special episode."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from app.models import Anime, AnimeLink, Item, MediaTypes


def _item(item_id):
    return get_object_or_404(Item, pk=item_id, media_type=MediaTypes.ANIME.value)


def _would_loop(user, parent, child):
    """Return True if parent already sits somewhere below child."""
    seen = set()
    while parent and parent.pk not in seen:
        if parent.pk == child.pk:
            return True
        seen.add(parent.pk)
        link = parent.anime_parent_links.filter(user=user).first()
        parent = link.parent if link else None
    return False


def _groups(links):
    """Return [(heading, [link])] in the order Seasons, Movies, Specials."""
    order = (
        (AnimeLink.Kind.SEASON, "Seasons"),
        (AnimeLink.Kind.MOVIE, "Movies"),
        (AnimeLink.Kind.SPECIAL, "Specials"),
    )
    rows = sorted(links, key=lambda row: (row.number or 0, row.child.title))
    return [
        (label, [x for x in rows if x.kind == kind])
        for kind, label in order
        if any(x.kind == kind for x in rows)
    ]


def _panel(request, item):
    mine = AnimeLink.objects.filter(user=request.user)
    tracked = (
        Anime.objects.filter(user=request.user)
        .exclude(item=item)
        .select_related("item")
        .order_by("item__title")
    )
    return render(
        request,
        "app/components/anime_links.html",
        {
            "item": item,
            "up": mine.filter(child=item).select_related("parent").first(),
            "down": mine.filter(parent=item).select_related("child"),
            "groups": _groups(mine.filter(parent=item).select_related("child")),
            "choices": [a.item for a in tracked],
            "kinds": AnimeLink.Kind.choices,
        },
    )


@login_required
def panel(request, item_id):
    """Show where this anime sits and what sits under it."""
    return _panel(request, _item(item_id))


@login_required
@require_POST
def link(request, item_id):
    """Set this entry as a season or special of another anime you track."""
    child = _item(item_id)
    parent = get_object_or_404(
        Item,
        pk=request.POST.get("parent", 0),
        media_type=MediaTypes.ANIME.value,
        anime__user=request.user,
    )
    kind = request.POST.get("kind", "")
    if kind not in AnimeLink.Kind.values or _would_loop(request.user, parent, child):
        return HttpResponse(status=400)
    number = request.POST.get("number", "").strip()
    AnimeLink.objects.update_or_create(
        user=request.user,
        child=child,
        defaults={
            "parent": parent,
            "kind": kind,
            "number": int(number) if number.isdigit() else None,
        },
    )
    return _panel(request, child)


@login_required
@require_POST
def unlink(request, item_id):
    """Take this entry out from under its parent."""
    child = _item(item_id)
    AnimeLink.objects.filter(user=request.user, child=child).delete()
    return _panel(request, child)
