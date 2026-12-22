"""Forms on the game page: modes, runs, identities, ranks, achievements, imports."""

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import F
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from catalog import art
from catalog.models import Kind, Work
from gameplay import achievements, analyzer, warframe
from gameplay.models import (
    Achievement,
    GameIdentity,
    PlayMode,
    RankSnapshot,
    Run,
)

MAX_UPLOAD = 20 * 1024 * 1024
GRID = "grid"
DAY_HOURS = 24


def _game(work_id):
    """Return the game work, or 404 for anything else."""
    return get_object_or_404(Work, pk=work_id, kind=Kind.GAME)


@login_required
def achievement_table(request):
    """Every achievement you have recorded, unlocked first."""
    rows = (
        Achievement.objects.filter(user=request.user)
        .select_related("work")
        .order_by(F("unlocked_at").desc(nulls_last=True), "work__title", "name")
    )
    return render(
        request,
        "gameplay/achievements.html",
        {
            "page": Paginator(rows, 100).get_page(request.GET.get("page")),
            "total": rows.count(),
            "unlocked": rows.exclude(unlocked_at=None).count(),
        },
    )


def _back(work):
    return redirect("ml_work", work_id=work.id)


def _number(text):
    try:
        return Decimal(text) if text.strip() else None
    except InvalidOperation:
        return None


def _day(text):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


@login_required
@require_POST
def set_mode(request, work_id):
    """Set the status of one play mode, and the completion flag."""
    work = _game(work_id)
    kind, status = request.POST.get("kind", ""), request.POST.get("status", "")
    completion = request.POST.get("completion", "")
    if status not in PlayMode.STATUSES.get(kind, ()) or completion not in (
        PlayMode.Completion.values
    ):
        messages.error(request, "Pick a status that fits that mode.")
    else:
        PlayMode.objects.update_or_create(
            user=request.user,
            work=work,
            kind=kind,
            defaults={"status": status, "completion": completion},
        )
    return _back(work)


@login_required
@require_POST
def add_run(request, work_id):
    """Add a playthrough by hand."""
    work = _game(work_id)
    post = request.POST
    Run.objects.create(
        user=request.user,
        work=work,
        label=post.get("label", "")[:120],
        started_on=_day(post.get("started_on", "")),
        ended_on=_day(post.get("ended_on", "")),
        hours=_number(post.get("hours", "")),
        outcome=post.get("outcome", "")[:40],
        note=post.get("note", ""),
    )
    return _back(work)


@login_required
@require_POST
def set_day(request, work_id):
    """Set the hours of one tapped day on the grid; zero clears it."""
    work = _game(work_id)
    day = _day(request.POST.get("date", ""))
    hours = _number(request.POST.get("hours", ""))
    bad_hours = hours is None or not 0 <= hours <= DAY_HOURS
    if not day or day > timezone.localdate() or bad_hours:
        return HttpResponseBadRequest("Give a past day and 0 to 24 hours.")
    key = {"user": request.user, "source": GRID, "source_ref": f"{work.id}:{day}"}
    if hours:
        Run.objects.update_or_create(
            **key, defaults={"work": work, "started_on": day, "hours": hours}
        )
    else:
        Run.objects.filter(**key).delete()
    return HttpResponse(status=204)


@login_required
@require_POST
def add_rank(request, work_id):
    """Add an identity if new, and a rank snapshot for today (or a given day)."""
    work = _game(work_id)
    post = request.POST
    handle = post.get("handle", "").strip()
    if not handle:
        messages.error(request, "Give a handle.")
        return _back(work)
    identity, _ = GameIdentity.objects.get_or_create(
        user=request.user,
        work=work,
        platform=post.get("platform", "").strip()[:40],
        handle=handle[:120],
        defaults={"player_id": post.get("player_id", "")[:120]},
    )
    rank = _number(post.get("rank", ""))
    if rank is not None:
        RankSnapshot.objects.update_or_create(
            identity=identity,
            label=post.get("label", "Rank").strip()[:60] or "Rank",
            taken_on=_day(post.get("taken_on", "")) or timezone.localdate(),
            defaults={"rank": int(rank), "season": post.get("season", "")[:40]},
        )
    return _back(work)


def _upload(request):
    upload = request.FILES.get("file")
    if upload is None or upload.size > MAX_UPLOAD:
        msg = "Choose a file under 20 MB."
        raise ValueError(msg)
    return upload.read().decode("utf-8-sig")


@login_required
@require_POST
def import_data(request, work_id):
    """Import a Warframe profile, achievements, or an analyzer summary file."""
    work = _game(work_id)
    what = request.POST.get("what", "")
    try:
        text = _upload(request)
        if what == "warframe":
            result = warframe.warframe(request.user, work, json.loads(text))
        elif what == "achievements":
            result = achievements.achievements_json(request.user, work, text)
        elif what == "analyzer":
            result = analyzer.analyzer_summary(
                request.user,
                work,
                json.loads(text),
                label=request.POST.get("label", ""),
            )
        else:
            msg = "Unknown import"
            raise ValueError(msg)  # noqa: TRY301
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as e:
        messages.error(request, f"Import stopped: {e}")
    else:
        messages.success(request, f"Imported: {result}")
    return _back(work)


@login_required
@require_POST
def fetch_achievements(request, work_id):
    """Fetch achievements live from Steam or RetroAchievements."""
    work = _game(work_id)
    post = request.POST
    try:
        if post.get("what") == "steam":
            result = achievements.steam_achievements(
                request.user, work, post.get("game_id", ""), post.get("account", "")
            )
        else:
            result = achievements.retro_achievements(
                request.user,
                work,
                post.get("game_id", ""),
                post.get("account", ""),
                post.get("api_key", ""),
            )
    except (ValueError, KeyError, TypeError, OSError) as e:
        messages.error(request, f"Fetch stopped: {e}")
    else:
        messages.success(request, f"Fetched: {result}")
    return _back(work)


@login_required
@require_POST
def fetch_art(request, work_id):
    """Fetch cover art from SteamGridDB; force replaces an existing image."""
    work = _game(work_id)
    try:
        url = art.apply_art(work, force=bool(request.POST.get("force")))
    except (ValueError, KeyError, OSError) as e:
        messages.error(request, f"Art fetch stopped: {e}")
    else:
        messages.success(request, "Art updated." if url else "Nothing changed.")
    return _back(work)
