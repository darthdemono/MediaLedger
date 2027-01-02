"""The Wrapped page, its exports and the story slides; `ml wrapped` shares export()."""

import base64
import csv
import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import parse_qsl

import requests
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import (
    content_disposition_header,
    urlencode,
)
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from app import share_card, wrapped, wrapped_art, wrapped_render
from listens import covers
from webapi.params import timezone_for

FORMATS = {
    "png": "image/png",
    "json": "application/json",
    "csv": "text/csv; charset=utf-8",
    "zip": "application/zip",
    "mp4": "video/mp4",
    "pages": "application/json",
}
MAX_HERO = 8_000_000
MAX_KEY = 250
ACTIONS = ("upload", "hide", "reset", "lead")
LISTS = ("top_artists", "top_albums", "top_songs")
LAYOUT_HELP = {
    "poster": "Panels for everything you tick, over as many pages as it needs.",
    "collage": "A cover grid for every ticked list; numbers and graphs follow.",
    "receipt": "A till receipt, split into several when it gets long.",
    "festival": "A line-up of your artists first, then everything else you ticked.",
    "iceberg": "Your artists by how unknown they are, then everything else.",
    "spotlight": "One full page for the number one of every list.",
}


def as_dict(params):
    """Flatten a QueryDict or dict; sections become one comma list."""
    plain = {k: params.get(k) for k in params}
    if hasattr(params, "getlist"):
        plain["sections"] = ",".join(params.getlist("sections"))
    return plain


def _for_layout(params, look):
    """Add what the layout cannot draw without, and fetch enough rows to fill it."""
    params = dict(params)
    chosen = wrapped.options(params)
    sections = list(chosen["sections"])
    layout = look["layout"]
    need = {"festival": "top_artists", "iceberg": "iceberg"}.get(layout)
    pictured = (*LISTS, *wrapped.Kind.values)
    if layout == "collage" and not set(sections) & set(pictured):
        need = "top_albums"
    if need and need not in sections:
        sections.insert(0, need)
    wanted = {"collage": look["cols"] * look["rows"], "festival": 40}.get(layout, 0)
    top_limit = max(look.get("limits", {}).values(), default=0)
    params["n"] = str(min(max(wanted, chosen["n"], top_limit), wrapped.MAX_N))
    params["sections"] = ",".join(sections)
    return params


def _trim(report, look, n):
    """Keep lists at their own limit (or n); only a grid or a line-up takes more."""
    limits = look.get("limits", {})
    for section in report["sections"]:
        key = section["key"]
        if look["layout"] == "collage" and any(r["art"] for r in section["rows"]):
            continue
        if look["layout"] == "festival" and key == "top_artists":
            continue
        if key.startswith(wrapped_render.RANKED):
            section["rows"] = section["rows"][: limits.get(key, n)]
    return report


def _drawn(user, params, tz, budget):
    """Return (look, report, art) for anything that draws pages."""
    look = wrapped_render.style(params)
    n = wrapped.options(params)["n"]
    data = _for_layout(params, look)
    # Keep rankings and page counts consistent across separate slide requests.
    for key in ("page", "fmt", "download", "picture_page"):
        data.pop(key, None)
    digest = wrapped.hash_key(json.dumps(data, sort_keys=True))
    report = cache.get_or_set(
        f"wrapped:pages:{user.pk}:{tz}:{budget}:{digest}",
        lambda: wrapped.build(user, data, tz, wrapped.Lookups(user, budget)),
        180,
    )
    art = wrapped_art.Art(user, budget if look.get("pictures", True) else 0)
    return look, _trim(report, look, n), art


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


def _pages(report, look, art, hero):
    """Yield (name, png) for every page."""
    for page in range(1, len(wrapped_render.pages(report, look, art, hero)) + 1):
        yield f"{page:02d}.png", wrapped_render.png(report, look, art, hero, page)


def _zip(report, look, art, hero):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as bundle:
        bundle.writestr("report.json", json.dumps(report, indent=1))
        for name, data in _pages(report, look, art, hero):
            bundle.writestr(name, data)
    return out.getvalue()


def _mp4(report, look, art, hero, seconds):
    if not shutil.which("ffmpeg"):
        msg = "ffmpeg is not installed here"
        raise wrapped.BadWrappedError(msg)
    width, height = wrapped_render.WIDTH, wrapped_render.HEIGHT
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)  # noqa: PLW2901
        for number, (_, data) in enumerate(_pages(report, look, art, hero)):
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
    seconds = wrapped.number(params, "seconds", 5, 2, 15)
    page = wrapped.number(params, "page", 1, 1, 500)
    if fmt in ("json", "csv"):
        look = wrapped_render.style(params)
        report = wrapped.build(user, params, tz, wrapped.Lookups(user, budget))
        data = _csv(report) if fmt == "csv" else json.dumps(report, indent=1).encode()
    else:
        look, report, art = _drawn(user, params, tz, budget)
        make = {
            "png": lambda: wrapped_render.png(report, look, art, hero, page),
            "pages": lambda: json.dumps(
                {
                    "pages": len(wrapped_render.pages(report, look, art, hero)),
                    "empty": [s["title"] for s in report["sections"] if not s["rows"]],
                }
            ).encode(),
            "zip": lambda: _zip(report, look, art, hero),
            "mp4": lambda: _mp4(report, look, art, hero, seconds),
        }
        data = make[fmt]()
    mark = f"-{page}" if fmt == "png" and page > 1 else ""
    suffix = "json" if fmt == "pages" else fmt
    name = f"wrapped-{report['period']}-{look['layout']}{mark}.{suffix}"
    return data, FORMATS[fmt], name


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


LIMIT = 60  # pictures listed on one page


def pictures(user, params, tz, budget=20, *, per_page=None):
    """List every picture these settings can use, the big top one first."""
    _, report, art = _drawn(user, params, tz, budget)
    found = {"lead": ("Big picture at the top", None)}
    for section in report["sections"]:
        for row in section["rows"]:
            if row["art"]:
                ref = tuple(row["art"])
                found.setdefault(wrapped_art.key(ref), (row["name"], ref))
    page = Paginator(list(found.items()), per_page or len(found)).get_page(
        params.get("picture_page")
    )
    page.object_list = [
        {
            "key": name,
            "name": label,
            "picture": art(ref) if ref else wrapped_render._lead(report, art, None),
            "own": wrapped_art.chosen(user, name)[0],
        }
        for name, (label, ref) in page
    ]
    return page


def change(user, name, action, data=None, source=None):
    """Replace, hide, reset or promote one picture."""
    if not name or len(name) > MAX_KEY or action not in ACTIONS:
        msg = "say which picture and what to do: " + ", ".join(ACTIONS)
        raise wrapped.BadWrappedError(msg)
    if action == "upload":
        if not data or len(data) > MAX_HERO:
            msg = "choose a picture of at most 8 MB"
            raise wrapped.BadWrappedError(msg)
    elif action == "lead":
        if source is None:
            msg = "that item has no picture to use"
            raise wrapped.BadWrappedError(msg)
        out = io.BytesIO()
        source.save(out, "JPEG", quality=90)
        name, data = "lead", out.getvalue()
    else:
        data = b"" if action == "hide" else None
    wrapped_art.choose(user, name, data)


def _thumb(picture):
    if picture is None:
        return ""
    small = picture.copy()
    small.thumbnail((160, 160))
    out = io.BytesIO()
    small.save(out, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


_PICTURE_ERRORS = {
    "choose a picture of at most 8 MB": "Choose a picture of at most 8 MB.",
    "that file is not a picture": "That file is not a supported picture.",
    "that item has no picture to use": "That item has no picture to use.",
    "invalid picture path": "Invalid picture key.",
}


@login_required
@require_http_methods(["GET", "POST"])
def pictures_view(request):
    """Show the pictures of one Wrapped and change them."""
    params = as_dict(request.GET)
    query = urlencode({k: v for k, v in params.items() if v and k != "picture_page"})
    tz = timezone_for(request)
    try:
        rows = pictures(request.user, params, tz, per_page=LIMIT)
        if request.method == "POST":
            name = request.POST.get("key", "")
            upload = request.FILES.get("file")
            change(
                request.user,
                name,
                request.POST.get("action", ""),
                upload.read(MAX_HERO + 1) if upload else None,
                next((r["picture"] for r in rows if r["key"] == name), None),
            )
            back = request.POST.get("next", "")
            wrapped_url = reverse("wrapped")
            if back.startswith(wrapped_url):
                return redirect(f"{wrapped_url}?{query}" if query else wrapped_url)
            pictures_url = reverse("wrapped_pictures")
            return redirect(f"{pictures_url}?{query}" if query else pictures_url)
    except wrapped.BadWrappedError as error:
        reason = _PICTURE_ERRORS.get(str(error), "Invalid Wrapped picture request.")
        return HttpResponseBadRequest(reason, content_type="text/plain")
    for row in rows:
        row["thumb"] = _thumb(row.pop("picture"))
    context = {"rows": rows, "query": query}
    return render(request, "app/wrapped_pictures.html", context)


@login_required
@require_GET
def export_view(request):
    """Serve one export."""
    try:
        data, kind, name = export(request.user, request.GET, timezone_for(request))
    except wrapped.BadWrappedError:
        return HttpResponseBadRequest(
            "Invalid Wrapped export request.", content_type="text/plain"
        )
    response = HttpResponse(data, content_type=kind)
    inline = not request.GET.get("download")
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
            ("n", "Default items", "5"),
            ("pad", "Pad all (blank=Insta)", ""),
            ("pad_top", "Pad top", ""),
            ("pad_bottom", "Pad bottom", ""),
            ("pad_left", "Pad left", ""),
            ("pad_right", "Pad right", ""),
            ("title_pad", "Below title (px)", "24"),
            ("radius", "Card corner radius", "24"),
            ("panel_opacity", "Card opacity (%)", "100"),
            ("border", "Card border (px)", "0"),
            ("scale", "Text scale (%)", "100"),
            ("card_scale", "Card scale (%)", "100"),
            ("cols", "Collage columns", "3"),
            ("rows", "Collage rows", "5"),
            ("gap", "Collage gap", "0"),
            ("tile_radius", "Tile corner radius", "0"),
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
            ("order", "Collage order", [(v, v.title()) for v in wrapped_render.ORDERS]),
            ("fill", "Collage fill", [(v, v.title()) for v in wrapped_render.FILLS]),
            (
                "tile_labels",
                "Collage labels",
                [(v, v.title()) for v in wrapped_render.TILE_LABELS],
            ),
        )
    ]
    toggles = [
        (name, label, params.get(name, default) == "1")
        for name, label, default in (
            ("pictures", "Show pictures", "1"),
            ("thumbs", "Covers in lists", "1"),
            ("show_name", "Show my name", "1"),
            ("show_period", "Show period", "1"),
            ("show_ranks", "Show rank numbers", "1"),
            ("show_moves", "Show change arrows", "1"),
            ("names", "Names on collage", "1"),
            ("counts", "Counts on collage", "0"),
        )
    ]
    theme_colors = look["colors"] if look else list(wrapped_render.THEMES["dark"])
    color_fields = [
        (name, label, params.get(name, ""), theme_colors[idx])
        for idx, (name, label) in enumerate(
            (
                ("bg_top", "BG top"),
                ("bg_bottom", "BG bottom"),
                ("panel", "Card fill"),
                ("text", "Text"),
                ("muted", "Quiet text"),
                ("accent", "Accent"),
            )
        )
    ]
    lead_own = wrapped_art.chosen(request.user, "lead")[0]
    editable_sections = []
    hidden_list = [
        h.strip() for h in str(params.get("hide") or "").split(",") if h.strip()
    ]
    if not error:
        try:
            _lk, rep, _art = _drawn(request.user, params, timezone_for(request), 0)
            editable_sections = [
                {
                    "key": s["key"],
                    "title": s["title"],
                    "rows": [r for r in s["rows"] if r.get("name")],
                }
                for s in rep["sections"]
                if s["rows"] and s["key"] not in (*wrapped_render.BARS, "totals")
            ]
        except wrapped.BadWrappedError:
            editable_sections = []
    chosen_list = list(chosen["sections"]) if chosen else list(wrapped.DEFAULT)
    span_map = look["spans"] if look else {}
    limit_map = look["limits"] if look else {}
    arranged = [
        {
            "key": k,
            "label": wrapped.SECTIONS.get(k, k),
            "span": span_map.get(k, "auto"),
            "limit": str(limit_map[k]) if k in limit_map else "",
        }
        for k in chosen_list
    ]
    context = {
        "params": params,
        "error": error,
        "query": query,
        "periods": wrapped.PERIODS.items(),
        "period": params.get("period") or "30d",
        "groups": [
            (title, [(k, wrapped.SECTIONS[k]) for k in keys])
            for title, keys in (
                ("Music", wrapped.MUSIC),
                ("All media", wrapped.MEDIA_EXTRA),
                ("Library", wrapped.Kind.values),
                ("More", wrapped.OTHER),
            )
        ],
        "about": LAYOUT_HELP,
        "chosen": chosen_list,
        "arranged": arranged,
        "layout": look["layout"] if look else "poster",
        "numbers": number_fields,
        "selects": selects,
        "toggles": toggles,
        "colors": color_fields,
        "lead_own": lead_own,
        "editable_sections": editable_sections,
        "hidden_list": hidden_list,
        "has_navidrome": covers.configured(),
    }
    return render(request, "app/wrapped.html", context)


@login_required
@require_GET
def story(request):
    """Show the chosen sections one at a time, like a story."""
    params = as_dict(request.GET)
    try:
        look, report, art = _drawn(request.user, params, timezone_for(request), 20)
        seconds = wrapped.number(params, "seconds", 5, 2, 15)
    except wrapped.BadWrappedError:
        return HttpResponseBadRequest(
            "Invalid Wrapped story request.", content_type="text/plain"
        )
    base = reverse("wrapped_export")
    keep = {k: v for k, v in params.items() if v and k not in ("fmt", "page")}
    total = len(wrapped_render.pages(report, look, art))
    slides = [f"{base}?{urlencode({**keep, 'page': i})}" for i in range(1, total + 1)]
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
    safe_query = urlencode(
        [(k, v) for k, v in parse_qsl(request.POST.get("query", "")) if v]
    )
    wrapped_url = reverse("wrapped")
    return redirect(f"{wrapped_url}?{safe_query}" if safe_query else wrapped_url)
