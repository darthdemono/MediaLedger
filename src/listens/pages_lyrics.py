"""Pick up to four lyric lines of a song and download them as a share card."""

import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import content_disposition_header

from app import share_card
from listens import covers, lyrics, video
from listens.models import Note, Take, Track
from listens.views import _own

DOWN = "Navidrome did not answer. Try again later."
NONE = "No lyrics found for this song."
MAX_ID_DIGITS, MAX_DIGITS = 11, 5
FAILED = "The video could not be made. Try a shorter one."
NO_FFMPEG = "Videos need ffmpeg installed on the server."


def _track(request, username, pk):
    """Return your song; the feature only exists with Navidrome set up."""
    _own(request, username)
    if not covers.configured():
        raise Http404
    return get_object_or_404(
        Track.objects.select_related("release"), pk=pk, user=request.user
    )


def _lines(track):
    """Return (lines, problem message)."""
    try:
        lines = lyrics.fetch(track)
    except lyrics.UnreachableError:
        return [], DOWN
    return lines, "" if lines else NONE


def _note(request):
    """Return the note id asked for, or None."""
    value = request.GET.get("note", "")
    return int(value) if value.isdigit() and len(value) <= MAX_ID_DIGITS else None


def _picture(user, username, track, note):
    """Return the address of the plain picture card of your comment, or ""."""
    if note and Note.objects.filter(user=user, track=track, pk=note).exists():
        return reverse("ml_note_share", args=[username, note])
    take = Take.objects.filter(user=user, track=track).first()
    return reverse("ml_take_share", args=[username, take.pk]) if take else ""


def _number(request, name, default):
    """Return a small whole number from the query."""
    value = request.GET.get(name, "")
    return int(value) if value.isdigit() and len(value) <= MAX_DIGITS else default


@login_required
def lyrics_page(request, username, pk):
    """Show the lyrics with a box per line."""
    track = _track(request, username, pk)
    lines, problem = _lines(track)
    note = _note(request)
    timed = [
        (index, f"{int(at) // 60}:{int(at) % 60:02d} {text}")
        for index, (at, text) in enumerate(lyrics.timed(track))
        if text.strip()
    ]
    return render(
        request,
        "listens/lyrics.html",
        {
            "subject": track,
            "lines": lines,
            "problem": problem,
            "max": lyrics.MAX_PICK,
            "has_comment": bool(lyrics.commentary(request.user, track, note)),
            "note": note,
            "picture": _picture(request.user, username, track, note),
            "commentary_first": bool(note or request.GET.get("mode") == "commentary"),
            "timed": timed,
            "seconds": video.SECONDS,
            "details": lyrics.DETAILS if covers.configured() else {},
            "section": "history",
            "tab": "songs",
        },
    )


@login_required
def lyrics_card(request, username, pk):
    """Draw the picked lines as a 9:16 PNG."""
    track = _track(request, username, pk)
    picked = set(request.GET.getlist("line"))
    lines, problem = _lines(track) if picked else ([], "")
    wanted = [line for i, line in enumerate(lines) if str(i) in picked]
    comment = ""
    if request.GET.get("mode") == "commentary":
        comment = lyrics.commentary(request.user, track, _note(request))
        if not comment:
            problem = problem or "You have written nothing about this song yet."
    fewest = 0 if comment else 1  # your words alone make a card
    if not problem and not fewest <= len(picked) <= lyrics.MAX_PICK:
        problem = f"Pick 1 to {lyrics.MAX_PICK} lines."
    if not problem and len(wanted) != len(picked):
        problem = "Those lines are no longer in the lyrics. Pick again."
    if problem:
        if problem not in (DOWN, NONE):  # the page shows those itself
            messages.error(request, problem)
        return redirect("ml_lyrics", username=username, pk=pk)
    media, cover = lyrics.card(track, wanted, comment)
    _add_details(request, track, media)
    return share_card.response(request, media, cover, story=True)


@login_required
def lyrics_video(request, username, pk):
    """Make a 15 to 60 second story video with the lyrics moving."""
    track = _track(request, username, pk)
    if request.GET.get("kind") == "still":
        return _still_video(request, username, track)
    lines = lyrics.timed(track)
    start = _number(request, "start", 0)
    if not lines or start >= len(lines):
        messages.error(request, "This song has no timed lyrics.")
        return redirect("ml_lyrics", username=username, pk=pk)
    media, cover = lyrics.card(track, [], "")
    if request.GET.get("mode") == "commentary":
        comment = lyrics.commentary(request.user, track, _note(request))
        media, cover = lyrics.card(track, [""], comment)  # keep the lyric layout
    _add_details(request, track, media)
    sound, problem = _sound(request, track)
    if problem:
        messages.error(request, problem)
        return redirect("ml_lyrics", username=username, pk=pk)
    try:
        data = video.render(
            media,
            request.user,
            lines,
            max(0, lines[start][0] - 0.5),
            _number(request, "seconds", 30),
            cover=cover,
            font=request.GET.get("font", ""),
            sound=sound,
        )
    except video.VideoError as error:
        messages.error(request, _why(error))
        return redirect("ml_lyrics", username=username, pk=pk)
    return _mp4(track, data)


def _why(error):
    return NO_FFMPEG if isinstance(error, video.NoFfmpegError) else FAILED


def _add_details(request, track, media):
    if request.GET.get("mode") == "commentary":  # your rating goes with your words
        take = Take.objects.filter(user=request.user, track=track).first()
        media.score = take.rating if take else None
    media.card_rows = lyrics.details(track, request.GET.getlist("detail"))


def _sound(request, track):
    """Return (song bytes or None, problem message)."""
    if request.GET.get("sound") != "song":
        return None, ""
    data = lyrics.audio(track)
    return data, "" if data else "Navidrome did not give the song. Try no sound."


def _seconds_in(text):
    """Read a start time written as 83 or 1:23; None when it is neither."""
    found = re.fullmatch(r"(?:(\d{1,3}):)?(\d{1,5})", text.strip() or "0")
    return int(found[1] or 0) * 60 + int(found[2]) if found else None


def _mp4(track, data):
    reply = HttpResponse(data, content_type="video/mp4")
    reply["Content-Disposition"] = content_disposition_header(
        as_attachment=True, filename=f"{track.title} - story.mp4"
    )
    reply["Cache-Control"] = "private, no-cache"
    return reply


def _still_video(request, username, track):
    """Make a video of one still card: picked plain lines, your words, or both."""
    picked = set(request.GET.getlist("line"))
    lines = _lines(track)[0] if picked else []
    wanted = [line for i, line in enumerate(lines) if str(i) in picked]
    comment = ""
    if request.GET.get("mode") == "commentary":
        comment = lyrics.commentary(request.user, track, _note(request))
    start = _seconds_in(request.GET.get("at", ""))
    sound, problem = _sound(request, track)
    if start is None:
        problem = "Write the start time as 1:23 or as seconds."
    elif len(picked) > lyrics.MAX_PICK:
        problem = f"Pick up to {lyrics.MAX_PICK} lines."
    elif not wanted and not comment:
        problem = "Pick a line or include your commentary."
    if not problem:
        media, cover = lyrics.card(track, wanted, comment)
        _add_details(request, track, media)
        png = share_card.render(
            media,
            request.user,
            cover=cover,
            font=request.GET.get("font", ""),
            story=True,
        )
        try:
            data = video.still(png, start, _number(request, "seconds", 30), sound=sound)
        except video.VideoError as error:
            problem = _why(error)
    if problem:
        messages.error(request, problem)
        return redirect("ml_lyrics", username=username, pk=track.pk)
    return _mp4(track, data)
