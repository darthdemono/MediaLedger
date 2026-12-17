"""Commentary for what you watch: comments on films, shows, seasons, episodes, anime."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.http import require_GET

from app import share_card
from app.models import TV, Anime, Episode, Movie, Season

KINDS = {"movie": Movie, "tv": TV, "season": Season, "episode": Episode, "anime": Anime}


def _owner(kind):
    return "related_season__user" if kind == "episode" else "user"


def rows(user, kind=""):
    """Return the user's non-empty comments, newest first within each kind."""
    out = []
    for name, model in KINDS.items():
        if kind and kind != name:
            continue
        query = model.objects.filter(**{_owner(name): user}).exclude(notes="")
        out.extend(
            {
                "kind": name,
                "id": media.id,
                "title": media.item.title + share_card._part(media.item),
                "score": media.score,
                "text": media.notes,
            }
            for media in query.select_related("item").order_by("-id")[:300]
        )
    return out


@login_required
@require_GET
def page(request):
    """Return the watch commentary list with a share card on every comment."""
    kind = request.GET.get("kind", "")
    kind = kind if kind in KINDS else ""
    context = {
        "rows": rows(request.user, kind),
        "kind": kind,
        "kinds": list(KINDS),
    }
    return render(request, "app/watch_commentary.html", context)
