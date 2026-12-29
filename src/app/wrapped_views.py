"""The Wrapped page, its exports and the story slides; `ml wrapped` shares export()."""

import csv
import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import requests
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import content_disposition_header, urlencode
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from PIL import Image

from app import share_card, wrapped, wrapped_art, wrapped_render
from listens import covers
from webapi.params import timezone_for

FORMATS = {
    "png": "image/png",
    "json": "application/json",
    "csv": "text/csv; charset=utf-8",
    "zip": "application/zip",
    "mp4": "video/mp4",
}
MAX_HERO = 8_000_000
LISTS = ("top_artists", "top_albums", "top_songs")


def as_dict(params):
    """Flatten a QueryDict or dict; sections become one comma list."""
    plain = {k: params.get(k) for k in params}
    if hasattr(params, "getlist"):
        plain["sections"] = ",".join(params.getlist("sections"))
    return plain


def _for_layout(params, look):
    """Make sure the report holds what the chosen layout draws."""
    params = dict(params)
    sections = wrapped.options(params)["sections"]
    need = {
        "collage": look["kind"],
        "festival": "top_artists",
        "iceberg": "iceberg",
    }.get(look["layout"])
    if need:
        sections = [need, *(s for s in sections if s != need)]
        if look["layout"] == "collage":
            params["n"] = str(min(look["cols"] * look["rows"], wrapped.MAX_N))
        if look["layout"] == "festival":
            params["n"] = "40"
    params["sections"] = ",".join(sections)
    return params


def _one(report, section):
    return {**report, "sections": [section]}


def _csv(report):
    out = io.StringIO()
    rows = csv.writer(out)
    rows.writerow(["section", "rank", "name", "detail", "value", "change"])
    for section in report["sections"]:
        for rank, row in enumerate(section["rows"], 1):
            cells = [
                section["key"],
                rank,
                row["name"],
                row["sub"],
                row["value"],
                row["move"],
            ]
            # a title starting with = or @ must not run as a spreadsheet formula
            rows.writerow(
                f"'{c}" if str(c).startswith(("=", "+", "@")) else c for c in cells
            )
    return out.getvalue().encode()


def _slides(report, look, art):
    """Yield (name, png) with one section per picture."""
    look = {**look, "layout": "poster"}
    for number, section in enumerate(report["sections"], 1):
        yield (
            f"{number:02d}-{section['key']}.png",
            wrapped_render.png(_one(report, section), look, art),
        )
    if not report["sections"]:  # an empty period still gives one slide
        yield "01-empty.png", wrapped_render.png(report, look, art)


def _zip(report, look, art):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as bundle:
        bundle.writestr("report.json", json.dumps(report, indent=1))
        for name, data in _slides(report, look, art):
            bundle.writestr(name, data)
    return out.getvalue()


def _mp4(report, look, art, seconds):
    if not shutil.which("ffmpeg"):
        msg = "ffmpeg is not installed here"
        raise wrapped.BadWrappedError(msg)
    width, height = wrapped_render.WIDTH, wrapped_render.HEIGHT
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)  # noqa: PLW2901
        for number, (_, data) in enumerate(_slides(report, look, art)):
            (folder / f"{number:03d}.png").write_bytes(data)
        out = folder / "wrapped.mp4"
        fit = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:-1:-1,format=yuv420p"
        )
        command = [
            *("ffmpeg", "-loglevel", "error", "-framerate", f"1/{seconds}"),
            *("-i", str(folder / "%03d.png"), "-vf", fit, "-r", "10"),
            *("-c:v", "libx264", "-preset", "ultrafast", str(out)),
        ]
        try:
            subprocess.run(command, check=True, timeout=300)  # noqa: S603
        except (OSError, subprocess.SubprocessError) as error:
            msg = "the video could not be made"
            raise wrapped.BadWrappedError(msg) from error
        return out.read_bytes()


def export(user, params, tz, *, hero=None, budget=20):
    """Return (bytes, content type, file name) for one set of parameters."""
    params = as_dict(params)
    fmt = params.get("fmt") or "png"
    if fmt not in FORMATS:
        msg = "fmt must be one of " + ", ".join(FORMATS)
        raise wrapped.BadWrappedError(msg)
    look = wrapped_render.style(params)
    if fmt == "png":
        params = _for_layout(params, look)
    seconds = wrapped.number(params, "seconds", 5, 2, 15)
    lookups = wrapped.Lookups(user, budget)
    report = wrapped.build(user, params, tz, lookups)
    art = wrapped_art.Art(user, budget)
    make = {
        "png": lambda: wrapped_render.png(report, look, art, hero),
        "json": lambda: json.dumps(report, indent=1).encode(),
        "csv": lambda: _csv(report),
        "zip": lambda: _zip(report, look, art),
        "mp4": lambda: _mp4(report, look, art, seconds),
    }
    name = f"wrapped-{report['period']}-{look['layout']}.{fmt}"
    return make[fmt](), FORMATS[fmt], name


def playlist(user, params, tz):
    """Make a Navidrome playlist of the period's top songs; return its length."""
    if not covers.configured():
        msg = "Navidrome is not set up"
        raise wrapped.BadWrappedError(msg)
    params = {**as_dict(params), "sections": "top_songs"}
    report = wrapped.build(user, params, tz)
    ids = wrapped.top_song_ids(report)
    if not ids:
        msg = "Navidrome has none of these songs"
        raise wrapped.BadWrappedError(msg)
    name = f"Wrapped {report['label']}"
    covers.subsonic("createPlaylist", name=name, songId=ids).raise_for_status()
    return len(ids)


def _hero(request):
    upload = request.FILES.get("hero")
    if upload is None:
        return None
    if upload.size > MAX_HERO:
        msg = "the picture is larger than 8 MB"
        raise wrapped.BadWrappedError(msg)
    try:
        return Image.open(upload).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        msg = "that file is not a picture"
        raise wrapped.BadWrappedError(msg) from error


@login_required
@require_http_methods(["GET", "POST"])
def export_view(request):
    """Serve one export; POST carries an own picture for the poster."""
    params = request.POST if request.method == "POST" else request.GET
    try:
        data, kind, name = export(
            request.user, params, timezone_for(request), hero=_hero(request)
        )
    except wrapped.BadWrappedError as error:
        return HttpResponseBadRequest(str(error), content_type="text/plain")
    response = HttpResponse(data, content_type=kind)
    inline = request.method == "GET" and not request.GET.get("download")
    response["Content-Disposition"] = content_disposition_header(not inline, name)
    response["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'"
    )
    return response


@login_required
@require_GET
def page(request):
    """Show the options and a preview."""
    params = as_dict(request.GET)
    error, look, chosen = "", None, None
    try:
        look = wrapped_render.style(params)
        chosen = wrapped.options(params)
        wrapped.period(params, request.user, timezone_for(request))
    except wrapped.BadWrappedError as problem:
        error = str(problem)
    query = urlencode({k: v for k, v in params.items() if v and k != "download"})
    number_fields = [
        (name, label, params.get(name, default))
        for name, label, default in (
            ("n", "Items per list", "5"),
            ("cols", "Collage columns", "3"),
            ("rows", "Collage rows", "5"),
            ("gap", "Collage gap", "0"),
            ("night_from", "Night starts (hour)", "0"),
            ("night_to", "Night ends (hour)", "6"),
            ("seconds", "Video seconds per slide", "5"),
        )
    ]
    selects = [
        (name, label, params.get(name, ""), choices)
        for name, label, choices in (
            ("layout", "Layout", [(v, v.title()) for v in wrapped_render.LAYOUTS]),
            ("theme", "Theme", [(v, v.title()) for v in wrapped_render.THEMES]),
            (
                "bg",
                "Background",
                [("theme", "Theme colour"), ("cover", "Blurred cover")],
            ),
            ("font", "Font", [("", "Default"), *share_card.FONT_CHOICES.items()]),
            ("metric", "Rank by", [("plays", "Plays"), ("minutes", "Minutes")]),
            ("kind", "Collage of", [(k, wrapped.SECTIONS[k]) for k in _kinds()]),
            ("order", "Collage order", [(v, v.title()) for v in wrapped_render.ORDERS]),
            ("fill", "Collage fill", [(v, v.title()) for v in wrapped_render.FILLS]),
        )
    ]
    toggles = [
        (name, label, params.get(name, default) == "1")
        for name, label, default in (
            ("show_name", "Show my name", "1"),
            ("thumbs", "Covers in lists", "1"),
            ("names", "Names on collage", "1"),
            ("counts", "Counts on collage", "0"),
        )
    ]
    context = {
        "params": params,
        "error": error,
        "query": query,
        "periods": wrapped.PERIODS.items(),
        "period": params.get("period") or "30d",
        "sections": wrapped.SECTIONS.items(),
        "chosen": chosen["sections"] if chosen else wrapped.DEFAULT,
        "layout": look["layout"] if look else "poster",
        "numbers": number_fields,
        "selects": selects,
        "toggles": toggles,
        "has_navidrome": covers.configured(),
    }
    return render(request, "app/wrapped.html", context)


def _kinds():
    return [*LISTS, *(k for k in wrapped.SECTIONS if k in wrapped.Kind.values)]


@login_required
@require_GET
def story(request):
    """Show the chosen sections one at a time, like a story."""
    params = as_dict(request.GET)
    try:
        report = wrapped.build(request.user, params, timezone_for(request))
        seconds = wrapped.number(params, "seconds", 5, 2, 15)
    except wrapped.BadWrappedError as error:
        return HttpResponseBadRequest(str(error), content_type="text/plain")
    base = reverse("wrapped_export")
    keep = {k: v for k, v in params.items() if v and k not in ("fmt", "layout")}
    slides = [
        f"{base}?{urlencode({**keep, 'sections': s['key']})}"
        for s in report["sections"]
    ]
    context = {"slides": slides, "seconds": seconds, "query": urlencode(keep)}
    return render(request, "app/wrapped_story.html", context)


@login_required
@require_POST
def playlist_view(request):
    """Save the top songs as a Navidrome playlist."""
    try:
        count = playlist(request.user, request.POST, timezone_for(request))
    except (wrapped.BadWrappedError, requests.RequestException, ValueError) as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"Playlist made with {count} songs.")
    query = request.POST.get("query", "")
    return redirect(f"{reverse('wrapped')}?{query}")
