"""Pages for the rip queue and the catch-up list."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from ledger import queues
from ownership import standing
from social import wants


@login_required
def rip_queue(request):
    """Discs you own that are not on a server."""
    return render(
        request, "ledger/rip_queue.html", {"rows": queues.rip_queue(request.user)}
    )


@login_required
def catch_up(request):
    """Show new releases in franchises you follow."""
    works = queues.catch_up(request.user)
    seasons = queues.new_episodes(request.user)
    held = standing.on_hand(request.user, [w.pk for w in works])
    for work in works:
        work.held = held.get(work.pk, "")
    held = standing.on_hand_by_item(request.user, [s["item"] for s in seasons])
    for season in seasons:
        season["held"] = held.get(season["item"].pk, "")
    wanted = set(wants.wanted(request.user).values_list("work_id", flat=True))
    return render(
        request,
        "ledger/catch_up.html",
        {"works": works, "seasons": seasons, "wanted": wanted},
    )
