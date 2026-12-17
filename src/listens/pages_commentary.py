"""Commentary: takes on artists, albums and songs, moment notes, and the feed."""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from app import share_card
from listens import entities, share
from listens.models import Artist, Listen, Note, Release, Take, Track
from listens.pages_detail import TAKE_FIELD
from listens.reactions import REACTIONS
from listens.views import _own

MODELS = {"artist": Artist, "album": Release, "song": Track}
URLS = {"artist": "ml_artist_page", "album": "ml_album_page", "song": "ml_track_page"}
MAX_TAGS = 12
FEED = 150


def _back(request, kind, pk):
    """Return to the page the form came from, else the subject page."""
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}):
        return redirect(nxt)
    return redirect(URLS[kind], username=request.user.username, pk=pk)


def _tags(text):
    """Return clean, unique, lower-case tags from a comma separated string."""
    out = []
    for raw in text.split(","):
        tag = " ".join(raw.lower().split())[:30]
        if tag and tag not in out:
            out.append(tag)
    return out[:MAX_TAGS]


def _score(value):
    """Return a 0.0 to 10.0 score from the form value, or None."""
    try:
        score = Decimal(value).quantize(Decimal("0.1"))
    except InvalidOperation:
        return None
    return score if 0 <= score <= 10 else None  # noqa: PLR2004


@login_required
@require_POST
def take_save(request, username, kind, pk):
    """Create, change or remove your take on one subject."""
    _own(request, username)
    if kind not in MODELS:
        raise Http404
    subject = get_object_or_404(MODELS[kind], pk=pk, user=request.user)
    where = {"user": request.user, TAKE_FIELD[kind]: subject}
    post = request.POST
    if post.get("delete"):
        Take.objects.filter(**where).delete()
        messages.success(request, "Take removed.")
        return _back(request, kind, pk)
    values = {
        "rating": _score(post.get("rating", "").strip()),
        "text": post.get("text", "").strip()[:20000],
        "loved": bool(post.get("loved")),
        "tags": _tags(post.get("tags", "")),
    }
    if not (
        values["rating"] is not None
        or values["text"]
        or values["loved"]
        or values["tags"]
    ):
        Take.objects.filter(**where).delete()
        messages.info(request, "Nothing to save, so no take.")
    else:
        Take.objects.update_or_create(**where, defaults=values)
        messages.success(request, "Saved.")
    return _back(request, kind, pk)


@login_required
@require_POST
def note_add(request, username, pk):
    """Add a reaction and note to a song, optionally pinned to one listen."""
    _own(request, username)
    track = get_object_or_404(Track, pk=pk, user=request.user)
    reaction = request.POST.get("reaction", "")
    text = request.POST.get("text", "").strip()[:500]
    if reaction not in dict(REACTIONS):
        reaction = ""
    if not reaction and not text:
        messages.error(request, "Pick a reaction or write a note.")
        return _back(request, "song", pk)
    listen = None
    if request.POST.get("listen", "").isdigit():
        listen = Listen.objects.filter(
            pk=request.POST["listen"], user=request.user, song=track
        ).first()
    Note.objects.create(
        user=request.user, track=track, listen=listen, reaction=reaction, text=text
    )
    messages.success(request, "Note added.")
    return _back(request, "song", pk)


@login_required
@require_POST
def note_edit(request, username, pk):
    """Change the reaction and text of one of your song notes."""
    _own(request, username)
    note = get_object_or_404(Note, pk=pk, user=request.user)
    reaction = request.POST.get("reaction", "")
    text = request.POST.get("text", "").strip()[:500]
    if reaction not in dict(REACTIONS):
        reaction = ""
    if not reaction and not text:
        messages.error(request, "Pick a reaction or write a note.")
    else:
        note.reaction, note.text = reaction, text
        note.save(update_fields=["reaction", "text"])
        messages.success(request, "Note saved.")
    return _back(request, "song", note.track_id)


@login_required
def take_share(request, username, pk):
    """Your take as a 1:1 PNG for social media."""
    _own(request, username)
    take = get_object_or_404(
        Take.objects.select_related("artist", "release", "track__release"),
        pk=pk,
        user=request.user,
    )
    media, cover = share.take_card(take)
    return share_card.response(request, media, cover)


@login_required
def note_share(request, username, pk):
    """Your song note as a 1:1 PNG for social media."""
    _own(request, username)
    note = get_object_or_404(
        Note.objects.select_related("track__release"), pk=pk, user=request.user
    )
    media, cover = share.note_card(note)
    return share_card.response(request, media, cover)


@login_required
@require_POST
def note_delete(request, username, pk):
    """Delete one of your notes."""
    _own(request, username)
    note = get_object_or_404(Note, pk=pk, user=request.user)
    track_pk = note.track_id
    note.delete()
    return _back(request, "song", track_pk)


@login_required
@require_POST
def artist_merge(request, username, pk):
    """Fold this artist into another one by name (fixes a wrong split)."""
    _own(request, username)
    source = get_object_or_404(Artist, pk=pk, user=request.user)
    name = request.POST.get("into", "").strip()
    target = entities.artist_for(request.user, name) if name else None
    if target and entities.merge_artists(source, target):
        messages.success(request, f"Merged into {target.name}.")
        return redirect("ml_artist_page", username=request.user.username, pk=target.pk)
    messages.error(request, "Type the name of another artist.")
    return _back(request, "artist", pk)


def _take_cover(take):
    """Return the Release id whose cover stands for this take's subject."""
    if take.release_id:
        return take.release_id
    if take.track_id:
        return take.track.release_id
    return (
        Release.objects.filter(artists=take.artist_id)
        .order_by("-cover_url", "pk")
        .values_list("pk", flat=True)
        .first()
    )


def _plays(user, take):
    """Count live listens of the take's artist, album or song."""
    where = {
        "artist_id": {"song__artists": take.artist_id},
        "release_id": {"song__release": take.release_id},
        "track_id": {"song": take.track_id},
    }
    for field, lookup in where.items():
        if getattr(take, field):
            return Listen.objects.filter(user=user, deleted_at=None, **lookup).count()
    return 0


@login_required
def commentary(request, username):
    """Everything you have said about music: takes and notes, newest first."""
    _own(request, username)
    show = request.GET.get("show", "all")
    subject = request.GET.get("s", "")
    q = request.GET.get("q", "")
    takes = Take.objects.filter(user=request.user).select_related(
        "artist", "release", "track"
    )
    if show == "loved":
        takes = takes.filter(loved=True)
    elif show == "rated":
        takes = takes.filter(rating__isnull=False)
    if subject in TAKE_FIELD:
        takes = takes.filter(**{TAKE_FIELD[subject] + "__isnull": False})
    items = [
        {
            "when": t.updated_at,
            "take": t,
            "cover": _take_cover(t),
            "label": (t.artist or t.release or t.track).__str__(),
            "plays": _plays(request.user, t),
        }
        for t in takes[:FEED]
    ]
    if show in {"all", "notes"} and subject in {"", "song"}:
        notes = Note.objects.filter(user=request.user).select_related("track")
        items += [
            {
                "when": n.created_at,
                "note": n,
                "cover": n.track.release_id,
                "label": n.track.title,
                "plays": Listen.objects.filter(
                    user=request.user, deleted_at=None, song=n.track
                ).count(),
            }
            for n in notes[:FEED]
        ]
    items.sort(key=lambda i: i["when"], reverse=True)
    found = entities.search(request.user, q) if q else ([], [], [])
    return render(
        request,
        "listens/commentary.html",
        {
            "items": items[:FEED],
            "show": show,
            "s": subject,
            "q": q,
            "found": found,
            "reactions": dict(REACTIONS),
            "section": "commentary",
            "tab": "commentary",
        },
    )
