"""Draw a Wrapped report: poster, collage, receipt, lineup, iceberg. All 9:16."""

import colorsys
import io
import math
from functools import partial

from PIL import (
    Image,
    ImageColor,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageOps,
    ImageStat,
)

from app import share_card
from app.wrapped import BadWrappedError, number

LAYOUTS = ("poster", "collage", "receipt", "festival", "iceberg", "spotlight")
# every picture is a 9:16 story
WIDTH, HEIGHT = 1080, 1920
# background top, background bottom, panel, text, quiet text, accent
THEMES = {
    "dark": ("#1f2328", "#14161a", "#2c3136", "#ffffff", "#b9c0c8", "#a5b4fc"),
    "black": ("#000000", "#000000", "#141414", "#ffffff", "#a3a3a3", "#bac964"),
    "light": ("#f7f7f3", "#e8e8e0", "#ffffff", "#17181a", "#565b63", "#4338ca"),
    "paper": ("#f6efdd", "#e9dcc0", "#fffaf0", "#2b2118", "#6b5a45", "#9a3412"),
    "sunset": ("#4a1942", "#1a0b1f", "#3b1436", "#fff4ec", "#f3b9a1", "#ff8a6b"),
    "forest": ("#14332a", "#07140f", "#183227", "#effaf3", "#a7ccb7", "#4ade80"),
    "ocean": ("#0b3a5e", "#041220", "#0d2b47", "#eef7ff", "#a8c8e4", "#38bdf8"),
    "candy": ("#ffd6ec", "#ffb3da", "#fff5fa", "#3b0b2a", "#7a3a60", "#be185d"),
    "crimson": ("#5c0a14", "#140205", "#3a0a10", "#fff1f2", "#f3b4bc", "#ff6b7a"),
    "midnight": ("#101a4a", "#05071c", "#141b45", "#eef0ff", "#b4bbf0", "#8b9cff"),
    "grape": ("#3b1066", "#150428", "#33145a", "#f7efff", "#d0b4f5", "#c77dff"),
    "mint": ("#d9fbe9", "#b7f0d6", "#f2fff8", "#06301f", "#2f6650", "#047857"),
    "peach": ("#ffe5d4", "#ffc9ad", "#fff6ef", "#40170a", "#7c4634", "#c2410c"),
    "sky": ("#e0f2fe", "#bae6fd", "#f5fbff", "#082f49", "#3a5f78", "#0369a1"),
    "lavender": ("#ede9fe", "#ddd6fe", "#faf8ff", "#2e1065", "#5b4b8a", "#6d28d9"),
    "gold": ("#1c1606", "#050400", "#2a220c", "#fff8e1", "#d9c98f", "#fbbf24"),
    "matrix": ("#001a08", "#000000", "#04210d", "#d6ffe0", "#86d99c", "#22ff66"),
    "synthwave": ("#2d0b59", "#06021a", "#24104a", "#fdf2ff", "#c9b6ff", "#00f0ff"),
    "vaporwave": ("#2a1a5e", "#4a1d5f", "#3a236e", "#fff0fb", "#d9c4ff", "#ff71ce"),
    "coffee": ("#3b2417", "#1a0f09", "#3a281d", "#f8ece0", "#cfb59f", "#e6a15c"),
    "slate": ("#334155", "#0f172a", "#1e293b", "#f8fafc", "#cbd5e1", "#2dd4bf"),
    "ember": ("#3a1500", "#0d0400", "#2e1304", "#fff3e8", "#e8bb98", "#ff8a1f"),
    "ice": ("#f0fdff", "#cffafe", "#ffffff", "#083344", "#3f6570", "#0e7490"),
    "rose": ("#3d0c24", "#12030b", "#3a1027", "#ffeef6", "#f0b3ce", "#fb7185"),
    "bubblegum": ("#7c3aed", "#db2777", "#4c1d95", "#ffffff", "#e9d5ff", "#fde047"),
    "lemon": ("#fef9c3", "#fde68a", "#fffdf0", "#2a2000", "#66550f", "#92400e"),
}
ORDERS = ("rank", "colour", "brightness")
FILLS = ("row", "column", "diagonal")
TILE_LABELS = ("overlay", "below", "none")
PAD = 48
# Official Instagram Stories 1080x1920 safe margins
INSTA_TOP, INSTA_BOTTOM, INSTA_LEFT, INSTA_RIGHT = 250, 250, 64, 64
MAX_HEIGHT = 12000  # receipt only; it is scaled into the story after
BARS = {"clock", "weekday", "ratings", "media_clock", "media_weekday", "media_months"}
RANKED = ("top_", "late", "disc", "best", "oldest")
ROW = 84
PLAIN_ROW = 72
COMPACT_ROW = 52
SPANS = ("auto", "left", "right", "half", "full")


def _spans(params):
    """Parse optional spans='clock:full,top_genres:half' into a dict."""
    raw = str(params.get("spans") or "").strip()
    out = {}
    if not raw:
        return out
    for part in raw.split(","):
        if ":" not in part:
            continue
        key, val = part.split(":", 1)
        key, val = key.strip(), val.strip()
        if key and val in SPANS and val != "auto":
            out[key] = val
    return out


def _span_of(section, look):
    """Return 'full', 'left', 'right', or 'half' for a section."""
    forced = look.get("spans", {}).get(section["key"])
    if forced in ("full", "left", "right", "half"):
        return forced
    if section["key"] in ("clock", "media_clock"):
        return "full"
    return "half"


def _sc(size, look):
    """Scale a card/row dimension by the user's card scale percent."""
    return max(1, round(size * look.get("card_scale", 100) / 100))


def _row_step(row, look):
    if row["art"] and look["thumbs"]:
        return _sc(ROW, look)
    if not row.get("sub"):
        return _sc(COMPACT_ROW, look)
    return _sc(PLAIN_ROW, look)


def _limits(params):
    """Parse optional limits='top_artists:10,top_genres:8' into a dict."""
    raw = str(params.get("limits") or "").strip()
    out = {}
    if not raw:
        return out
    for part in raw.split(","):
        if ":" not in part:
            continue
        key, val = part.split(":", 1)
        key, val = key.strip(), val.strip()
        if key and val.isdigit():
            out[key] = max(1, min(100, int(val)))
    return out


def _opt_pad(params, name, fallback):
    raw = str(params.get(name) or "").strip()
    if not raw:
        return fallback
    return number(params, name, fallback, 0, 400)


def _pads(look):
    """Return (top, bottom, left, right) canvas padding."""
    return (
        look.get("pad_top", INSTA_TOP),
        look.get("pad_bottom", INSTA_BOTTOM),
        look.get("pad_left", INSTA_LEFT),
        look.get("pad_right", INSTA_RIGHT),
    )


def _hex(params, name):
    """Return '#rrggbb' for an optional hex colour parameter, or ''."""
    value = str(params.get(name) or "").strip().lstrip("#")
    if not value:
        return ""
    if len(value) != 6 or not all(c in "0123456789abcdefABCDEF" for c in value):  # noqa: PLR2004
        msg = f"{name} must be a hex colour such as bac964"
        raise BadWrappedError(msg)
    return "#" + value


def _sz(size, look):
    """Scale a font size by the user's text scale percent."""
    return max(10, round(size * look.get("scale", 100) / 100))


def style(params):
    """Return the checked look options."""

    def pick(name, allowed, default):
        value = params.get(name) or default
        if value not in allowed:
            msg = f"{name} must be one of " + ", ".join(allowed)
            raise BadWrappedError(msg)
        return value

    def on(name, default):
        return str(params.get(name) or default) in ("1", "on", "true")

    colors = list(THEMES[pick("theme", tuple(THEMES), "dark")])
    for idx, key in enumerate(
        ("bg_top", "bg_bottom", "panel", "text", "muted", "accent")
    ):
        override = _hex(params, key)
        if override:
            colors[idx] = override
    pictures_on = on("pictures", "1")
    return {
        "layout": pick("layout", LAYOUTS, "poster"),
        "colors": colors,
        "blur": pick("bg", ("theme", "cover"), "theme") == "cover",
        "font": pick("font", ("", *share_card.FONT_CHOICES), ""),
        "title": str(params.get("title") or "")[:60],
        "subtitle": str(params.get("subtitle") or "").strip()[:80],
        "footer": str(params.get("footer") or "")[:80],
        "show_name": on("show_name", "1"),
        "show_period": on("show_period", "1"),
        "show_ranks": on("show_ranks", "1"),
        "show_moves": on("show_moves", "1"),
        "scale": number(params, "scale", 100, 80, 130),
        "card_scale": number(params, "card_scale", 100, 60, 150),
        "title_pad": number(params, "title_pad", 24, 0, 200),
        "pictures": pictures_on,
        "thumbs": on("thumbs", "1") and pictures_on,
        "radius": number(params, "radius", 24, 0, 48),
        "tile_radius": number(params, "tile_radius", 0, 0, 48),
        "panel_opacity": number(params, "panel_opacity", 100, 0, 100),
        "border": number(params, "border", 0, 0, 8),
        "pad": _opt_pad(params, "pad", PAD),
        "pad_top": _opt_pad(
            params, "pad_top", _opt_pad(params, "pad", INSTA_TOP)
        ),
        "pad_bottom": _opt_pad(
            params, "pad_bottom", _opt_pad(params, "pad", INSTA_BOTTOM)
        ),
        "pad_left": _opt_pad(
            params, "pad_left", _opt_pad(params, "pad", INSTA_LEFT)
        ),
        "pad_right": _opt_pad(
            params, "pad_right", _opt_pad(params, "pad", INSTA_RIGHT)
        ),
        "cols": number(params, "cols", 3, 1, 10),
        "rows": number(params, "rows", 5, 1, 10),
        "names": on("names", "1"),
        "counts": on("counts", "0"),
        "tile_labels": pick("tile_labels", TILE_LABELS, "overlay"),
        "order": pick("order", ORDERS, "rank"),
        "fill": pick("fill", FILLS, "row"),
        "gap": number(params, "gap", 0, 0, 40),
        "spans": _spans(params),
        "limits": _limits(params),
    }


def _font(size, weight="Regular", text=""):
    return share_card._font(weight, size, text)


def _text(draw, xy, text, size, fill, width, weight="Regular", *, align="left"):  # noqa: PLR0913, PLR0917
    """Draw one line cut to the width; align left, right or centre at xy."""
    text = str(text)
    font = _font(size, weight, text)
    length = share_card._length
    if length(draw, text, font) > width:
        while text and length(draw, text + share_card.ELLIPSIS, font) > width:
            text = text[:-1]
        text = text.rstrip() + share_card.ELLIPSIS
    wide = length(draw, text, font)
    x = xy[0] - {"left": 0, "right": wide, "centre": wide / 2}[align]
    share_card._put(draw, (x, xy[1]), text, font, fill=fill)
    return wide


def _tile(picture, name, size, colors):  # noqa: ARG001
    """Return a square cover, else the first letter on a colour made from the name."""
    if picture is not None:
        return ImageOps.fit(picture, (size, size))
    hue = (sum(map(ord, name)) % 360) / 360
    rgb = tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hue, 0.45, 0.55))
    tile = Image.new("RGB", (size, size), rgb)
    letter = (name.strip() or "?")[0].upper()
    ImageDraw.Draw(tile).text(
        (size / 2, size / 2),
        letter,
        font=_font(max(size // 2, 8), "Bold", letter),
        fill="#ffffff",
        anchor="mm",
    )
    return tile


def _light(colour):
    r, g, b = ImageColor.getrgb(colour)
    return 0.299 * r + 0.587 * g + 0.114 * b > 140  # noqa: PLR2004


def _gradient(width, height, colors):
    top = Image.new("RGB", (width, height), colors[0])
    bottom = Image.new("RGB", (width, height), colors[1])
    fade = Image.linear_gradient("L").resize((width, height))
    return Image.composite(bottom, top, fade)


def _canvas(width, height, look, cover):
    if look["blur"] and cover is not None:
        big = ImageOps.fit(cover, (width, height)).filter(ImageFilter.GaussianBlur(40))
        if _light(look["colors"][0]):
            return Image.blend(big, Image.new("RGB", big.size, "#ffffff"), 0.7)
        return ImageEnhance.Brightness(big).enhance(0.3)
    return _gradient(width, height, look["colors"])


def _story(image, look):
    """Fit any picture into the 9:16 frame on the theme's background."""
    if image.size == (WIDTH, HEIGHT):
        return image
    frame = _gradient(WIDTH, HEIGHT, look["colors"])
    fitted = ImageOps.contain(image, (WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    frame.paste(fitted, ((WIDTH - fitted.width) // 2, (HEIGHT - fitted.height) // 2))
    return frame


def _rows(report, key):
    return next((s["rows"] for s in report["sections"] if s["key"] == key), [])


def _paste_rounded(canvas, tile, xy, radius=0, border=0, accent="#ffffff"):
    """Paste a square/rect tile with optional rounded corners and border."""
    x, y = xy
    w, h = tile.size
    if radius > 0:
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
        canvas.paste(tile, xy, mask)
    else:
        canvas.paste(tile, xy)
    if border > 0:
        draw = ImageDraw.Draw(canvas)
        if radius > 0:
            draw.rounded_rectangle(
                (x, y, x + w - 1, y + h - 1), radius, outline=accent, width=border
            )
        else:
            draw.rectangle(
                (x, y, x + w - 1, y + h - 1), outline=accent, width=border
            )


def _panel(image, draw, box, look):
    """Draw a rounded panel with configurable opacity and border."""
    x, y, width, height = box
    _, _, panel, _, _, accent = look["colors"]
    radius = look.get("radius", 24)
    opacity = look.get("panel_opacity", 100)
    border = look.get("border", 0)
    rect = (x, y, x + width, y + height - 16)
    if opacity < 100:  # noqa: PLR2004
        r, g, b = ImageColor.getrgb(panel)
        alpha = round(255 * opacity / 100)
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rounded_rectangle(
            rect, radius, fill=(r, g, b, alpha)
        )
        composited = Image.alpha_composite(image.convert("RGBA"), overlay).convert(
            "RGB"
        )
        image.paste(composited)
    else:
        draw.rounded_rectangle(rect, radius, fill=panel)
    if border > 0:
        draw.rounded_rectangle(rect, radius, outline=accent, width=border)


def _footer(draw, look):
    """Draw optional footer text centred near the bottom."""
    text = look.get("footer") or ""
    if not text:
        return
    _pt, pb, pl, pr = _pads(look)
    avail = max(100, WIDTH - pl - pr)
    _text(
        draw,
        (pl + avail / 2, HEIGHT - max(pb // 2, 20) - _sz(22, look)),
        text,
        _sz(22, look),
        look["colors"][4],
        avail,
        align="centre",
    )


def _lead(report, art, hero, look=None):
    if look is not None and not look.get("pictures", True):
        return None
    if hero is not None:
        return hero
    own, picture = art.lead()
    if own:
        return picture
    for section in report["sections"]:
        for row in section["rows"][:3]:
            if row["art"] and (found := art(row["art"])) is not None:
                return found
    return None


def _height(section, look):
    if section["key"] in BARS:
        return _sc(280, look)
    head_pad = _sc(104, look)
    if section["key"] in ("totals", "media_totals"):
        return head_pad + math.ceil(len(section["rows"]) / 2) * _sc(96, look)
    return head_pad + sum(_row_step(row, look) for row in section["rows"])


def _bars(draw, rows, x, y, width, colors, *, key=""):
    top = max((row["value"] for row in rows), default=1) or 1
    step = width / max(len(rows), 1)
    is_clock = key in ("clock", "media_clock") or len(rows) > 7  # noqa: PLR2004
    every = (1 if step >= 34 else 2 if step >= 22 else 3) if is_clock else 1  # noqa: PLR2004
    for i, row in enumerate(rows):
        left = x + i * step
        tall = 170 * row["value"] / top
        bar_h = max(tall, 2) if row["value"] > 0 else 0
        draw.rectangle(
            (left + 1, y + 170 - bar_h, left + step - 3, y + 170), fill=colors[5]
        )
        if not is_clock or i % every == 0:
            name = row["name"][:2] if is_clock else row["name"][:3]
            size = 18 if (is_clock and every == 1) else 20
            draw.text(
                (left + step / 2 - 1, y + 180),
                name,
                font=_font(size),
                fill=colors[4],
                anchor="mt",
            )


def _block(image, draw, section, box, look, art):  # noqa: C901, PLR0915
    """Draw one section in a panel at box = (x, y, width, height)."""
    x, y, width, _height = box
    _, _, _, ink, quiet, accent = look["colors"]
    _panel(image, draw, box, look)
    _text(
        draw,
        (x + 24, y + 18),
        section["title"],
        _sz(32, look),
        accent,
        width - 48,
        "Bold",
    )
    y += _sc(72, look)
    rows = section["rows"]
    if section["key"] in BARS:
        _bars(draw, rows, x + 24, y, width - 48, look["colors"], key=section["key"])
        return
    if section["key"] in ("totals", "media_totals"):
        inner = width - 48
        col_l = int(inner * 0.42)
        col_r = inner - col_l
        cell_h = _sc(96, look)
        for i, row in enumerate(rows):
            is_right = i % 2 == 1
            left = x + 24 + (col_l if is_right else 0)
            col_w = col_r if is_right else col_l
            top = y + (i // 2) * cell_h
            used = _text(
                draw,
                (left, top),
                row["value"],
                _sz(46, look),
                ink,
                col_w - 8,
                "ExtraBold",
            )
            if look.get("show_moves", True) and row["move"] and used < col_w - 72:
                _text(
                    draw,
                    (left + used + 8, top + _sc(20, look)),
                    row["move"],
                    _sz(22, look),
                    accent,
                    col_w - used - 16,
                )
            _text(
                draw,
                (left, top + _sc(58, look)),
                row["name"],
                _sz(24, look),
                quiet,
                col_w - 8,
            )
        return
    place = section.get("from", 0)
    edge = x + width - 24
    thumb_sz = _sc(68, look)
    sub_y = _sc(40, look)
    for row in rows:
        thumb = bool(row["art"]) and look["thumbs"]
        left = x + 24
        counted = row["art"] or section["key"] == "top_genres"
        if (
            look.get("show_ranks", True)
            and section["key"].startswith(RANKED)
            and counted
        ):
            place += 1
            _text(
                draw,
                (left, y + _sc(16, look)),
                place,
                _sz(30, look),
                quiet,
                _sc(48, look),
                "Bold",
            )
            left += _sc(50, look)
        if thumb:
            tile = _tile(art(row["art"]), row["name"], thumb_sz, look["colors"])
            _paste_rounded(
                image,
                tile,
                (left, y),
                min(look.get("tile_radius", 0), thumb_sz // 2),
                min(look.get("border", 0), 4),
                accent,
            )
            left += _sc(84, look)
        # single horizontal line when there is no subtitle (e.g. genres)
        move = row["move"] if look.get("show_moves", True) else ""
        second = " ".join(str(t) for t in (row["value"], move) if t != "")
        step = _row_step(row, look)
        if not row["sub"] and not thumb:
            ty = y + (step - _sz(30, look)) // 2 - 2
            used = 0
            if second:
                used = _text(
                    draw,
                    (edge, ty + 3),
                    second,
                    _sz(24, look),
                    accent,
                    220,
                    "Bold",
                    align="right",
                )
            _text(
                draw,
                (left, ty),
                row["name"],
                _sz(28, look),
                ink,
                edge - left - used - 16,
                "Bold",
            )
        else:
            _text(
                draw,
                (left, y + 2),
                row["name"],
                _sz(30, look),
                ink,
                edge - left,
                "Bold",
            )
            used = 0
            if second:
                used = _text(
                    draw,
                    (edge, y + sub_y),
                    second,
                    _sz(22, look),
                    accent,
                    240,
                    align="right",
                )
            if row["sub"]:
                _text(
                    draw,
                    (left, y + sub_y),
                    row["sub"],
                    _sz(23, look),
                    quiet,
                    edge - left - used - 16,
                )
        y += step


TOP = PAD + 184  # under the title
BOTTOM = HEIGHT - PAD
ATOMIC = BARS | {"totals", "media_totals"}


def _header_layout(look):
    """Return (line_y, sub_y, bar_y, bottom_y) relative to pt."""
    pt, _pb, _pl, _pr = _pads(look)
    y = pt + _sz(76, look) + 22
    line_y = y
    if look.get("show_period", True) or look.get("show_name", True):
        y += _sz(34, look) + 18
    sub_y = y
    bar_y = 0
    if look.get("subtitle"):
        y += _sz(26, look) + 20
        bar_y = y
        y += 6
    return line_y, sub_y, bar_y, y


def _bounds(look):
    _pt, pb, pl, pr = _pads(look)
    _, _, _, hdr_bottom = _header_layout(look)
    top = hdr_bottom + look.get("title_pad", 24)
    bottom = HEIGHT - pb - (36 if look.get("footer") else 0)
    return pl, pr, top, bottom


def _flow(sections, look, first_top):  # noqa: C901, PLR0912, PLR0915
    """Pack sections into 2-column bands and full-width rows, keeping order."""
    pl, pr, top_y, bottom_y = _bounds(look)
    gap = 16
    full_w = WIDTH - pl - pr
    half_w = (full_w - gap) // 2
    pages, places = [], []
    col_y = [first_top, first_top]
    cur_top = first_top

    def new_page():
        nonlocal places, col_y, cur_top
        if places:
            pages.append((places, cur_top))
        places = []
        cur_top = top_y
        col_y = [top_y, top_y]

    for section in sections:
        span = _span_of(section, look)
        start = 0
        while True:
            left = section["rows"][start:]
            if span == "full":
                y = max(col_y)
                if section["key"] in ATOMIC:
                    part, tall = left, _height(section, look)
                    fits = y + tall <= bottom_y
                else:
                    part, tall = [], 92
                    for row in left:
                        step = _row_step(row, look)
                        if y + tall + step > bottom_y:
                            break
                        part.append(row)
                        tall += step
                    fits = len(part) >= min(3, len(left))
                if not fits:
                    if places:
                        new_page()
                        continue
                    part = left
                    tall = _height({**section, "rows": part}, look)
                part_sec = {**section, "rows": part, "from": start}
                places.append((part_sec, (pl, y, full_w, tall)))
                col_y = [y + tall, y + tall]
                start += len(part)
                if start >= len(section["rows"]):
                    break
            else:
                # place in forced column (left/right) or whichever column is shorter
                if span == "left":
                    col = 0
                elif span == "right":
                    col = 1
                else:
                    col = 0 if col_y[0] <= col_y[1] else 1
                y = col_y[col]
                if section["key"] in ATOMIC:
                    part, tall = left, _height(section, look)
                    fits = y + tall <= bottom_y
                else:
                    part, tall = [], 92
                    for row in left:
                        step = _row_step(row, look)
                        if y + tall + step > bottom_y:
                            break
                        part.append(row)
                        tall += step
                    fits = len(part) >= min(3, len(left))
                if not fits and span == "half":
                    other = 1 - col
                    if col_y[other] < y:
                        col = other
                        y = col_y[col]
                        if section["key"] in ATOMIC:
                            part, tall = left, _height(section, look)
                            fits = y + tall <= bottom_y
                        else:
                            part, tall = [], 92
                            for row in left:
                                step = _row_step(row, look)
                                if y + tall + step > bottom_y:
                                    break
                                part.append(row)
                                tall += step
                            fits = len(part) >= min(3, len(left))
                if not fits:
                    new_page()
                    continue
                x = pl + col * (half_w + gap)
                part_sec = {**section, "rows": part, "from": start}
                places.append((part_sec, (x, y, half_w, tall)))
                col_y[col] = y + tall
                start += len(part)
                if start >= len(section["rows"]):
                    break
    if places:
        pages.append((places, cur_top))
    return [
        pl_list
        if any(_span_of(s, look) in ("left", "right") for s, _ in pl_list)
        else _widen(pl_list, top, pl, pr, bottom_y)
        for pl_list, top in pages
    ]


def _widen(places, top, pl=PAD, pr=PAD, bottom=BOTTOM):
    """Stack a page that fits one column at full width."""
    if sum(box[3] for _, box in places) > bottom - top:
        return places
    out, y = [], top
    for section, box in places:
        out.append((section, (pl, y, WIDTH - pl - pr, box[3])))
        y += box[3]
    return out


def _header(draw, report, look, head, mark=""):
    pt, _pb, pl, pr = _pads(look)
    avail = WIDTH - pl - pr
    _, _, _, ink, quiet, accent = look["colors"]
    line_y, sub_y, bar_y, _bottom = _header_layout(look)
    _text(draw, (pl, pt), head, _sz(76, look), ink, avail, "ExtraBold")
    parts = []
    if look.get("show_period", True):
        parts.append(report["label"])
    if look["show_name"]:
        parts.append(report["user"])
    line = "  /  ".join(parts)
    if line or mark:
        _text(
            draw,
            (pl, line_y),
            line,
            _sz(34, look),
            accent,
            avail - 120,
            "Bold",
        )
    if mark:
        if look.get("subtitle"):
            my = sub_y
            msz = _sz(26, look)
        elif look.get("show_period", True) or look.get("show_name", True):
            my = line_y
            msz = _sz(34, look)
        else:
            my = pt + 22
            msz = _sz(34, look)
        right = (WIDTH - pr, my)
        _text(draw, right, mark, msz, accent, 110, "Bold", align="right")
    if look.get("subtitle"):
        _text(
            draw,
            (pl, sub_y),
            look["subtitle"],
            _sz(26, look),
            quiet,
            avail - (120 if mark else 0),
        )
        draw.rectangle((pl, bar_y, pl + 120, bar_y + 6), fill=accent)


def poster(report, look, art, hero=None, *, lead=True):
    """Return one page maker per 9:16 page of list and number panels."""
    cover = _lead(report, art, hero, look) if lead else None
    sections = report["sections"]
    pl, pr, top_y, bottom_y = _bounds(look)
    avail_w = WIDTH - pl - pr
    side = 460 if cover is not None else 0
    first = top_y + (side + 24 if side else 0)
    plan = _flow(sections, look, first) or [[]]
    if side and len(plan) == 1 and plan[0]:
        # spare room goes to the lead picture
        need = max(y + tall for _, (_, y, _, tall) in plan[0])
        grow = max(0, min(bottom_y - need, avail_w - side))
        side += grow
        plan = [[(s, (x, y + grow, w, t)) for s, (x, y, w, t) in plan[0]]]

    def draw_page(number):
        image = _canvas(WIDTH, HEIGHT, look, cover)
        draw = ImageDraw.Draw(image)
        mark = f"{number + 1}/{len(plan)}" if len(plan) > 1 else ""
        _header(draw, report, look, look["title"] or "Wrapped", mark)
        if side and not number:
            picture = _tile(cover, "W", side, look["colors"])
            _paste_rounded(
                image,
                picture,
                (pl + (avail_w - side) // 2, top_y),
                look.get("radius", 24),
                look.get("border", 0),
                look["colors"][5],
            )
        for section, box in plan[number]:
            _block(image, draw, section, box, look, art)
        if not sections:
            empty = "Nothing logged in this period."
            _text(
                draw, (pl, top_y), empty, _sz(36, look), look["colors"][4], avail_w
            )
        _footer(draw, look)
        return image

    return [partial(draw_page, number) for number in range(len(plan))]


def _cells(cols, rows, fill):
    cells = [(c, r) for r in range(rows) for c in range(cols)]
    if fill == "column":
        cells.sort()
    elif fill == "diagonal":
        cells.sort(key=lambda cell: (cell[0] + cell[1], cell[1]))
    return cells


def collage(section, report, look, art):  # noqa: PLR0915
    """Draw one list as a grid of covers, with or without names and counts."""
    items = [r for r in section["rows"] if r["art"]]
    items = items[: look["cols"] * look["rows"]]
    cols = min(look["cols"], len(items))
    rows = min(look["rows"], math.ceil(len(items) / cols))
    gap = look["gap"]
    pl, pr, top_y, bottom_y = _bounds(look)
    mode = look.get("tile_labels", "overlay")
    show_labels = mode != "none" and (look["names"] or look["counts"])
    below_h = 54 if (show_labels and mode == "below") else 0
    avail_w = WIDTH - pl - pr
    avail_h = bottom_y - top_y
    side = min(
        (avail_w - (cols + 1) * gap) // cols,
        (avail_h - (rows + 1) * gap - rows * below_h) // rows,
    )
    side = max(side, 24)
    pictures_on = look.get("pictures", True)
    tiles = [
        (
            r,
            _tile(
                art(r["art"]) if pictures_on else None,
                r["name"],
                side,
                look["colors"],
            ),
        )
        for r in items
    ]
    if look["order"] != "rank":

        def key(pair):
            r, g, b = (v / 255 for v in ImageStat.Stat(pair[1]).mean[:3])
            hue, _, value = colorsys.rgb_to_hsv(r, g, b)
            return hue if look["order"] == "colour" else -value

        tiles.sort(key=key)
    image = _gradient(WIDTH, HEIGHT, look["colors"])
    draw_canvas = ImageDraw.Draw(image)
    head = look["title"] or section["title"]
    _header(draw_canvas, report, look, head)
    cell_h = side + below_h
    left = pl + (avail_w - cols * side - (cols + 1) * gap) // 2
    top = top_y + (avail_h - rows * cell_h - (rows + 1) * gap) // 2
    cells = _cells(cols, rows, look["fill"])
    _, _, _, ink, quiet, accent = look["colors"]
    for (col, line), (row, tile) in zip(cells, tiles, strict=False):
        label = [row["name"], row["sub"]] if look["names"] else []
        if look["counts"]:
            label.append(row["value"])
        label = [t for t in label if t]
        if show_labels and mode == "overlay" and label:
            size = max(side // 18, 11)
            tall = len(label) * (size + 6) + 10
            shade = tile.crop((0, side - tall, side, side))
            tile.paste(ImageEnhance.Brightness(shade).enhance(0.3), (0, side - tall))
            draw = ImageDraw.Draw(tile)
            for i, text in enumerate(label):
                y = side - tall + 4 + i * (size + 6)
                _text(draw, (8, y), text, size, "#ffffff", side - 16, "Bold")
        x = left + gap + col * (side + gap)
        y = top + gap + line * (cell_h + gap)
        _paste_rounded(
            image,
            tile,
            (x, y),
            look.get("tile_radius", 0),
            look.get("border", 0),
            accent,
        )
        if show_labels and mode == "below" and label:
            size = max(min(side // 14, 22), 11)
            _text(draw_canvas, (x, y + side + 6), label[0], size, ink, side, "Bold")
            if len(label) > 1:
                _text(
                    draw_canvas,
                    (x, y + side + 6 + size + 4),
                    label[-1],
                    max(size - 2, 10),
                    quiet,
                    side,
                )
    _footer(draw_canvas, look)
    return image


def _slips(sections, limit=24):
    """Split the sections so each receipt stays about 9:16."""
    pages, page, used = [], [], 0
    for section in sections:
        start = 0
        while start < len(section["rows"]):
            room = limit - used - 3
            if room < min(3, len(section["rows"]) - start):
                pages.append(page)
                page, used = [], 0
                continue
            part = section["rows"][start : start + room]
            page.append({**section, "rows": part, "from": start})
            used += len(part) + 3
            start += len(part)
    return [*pages, page] if page or not pages else pages


def receipt(report, look):
    """Print a till receipt."""
    width, line = 800, 40
    paper, ink = look["colors"][2], look["colors"][3]
    lines = sum(len(s["rows"]) + 3 for s in report["sections"]) + 12
    image = Image.new("RGB", (width, min(lines * line + 200, MAX_HEIGHT)), paper)
    draw = ImageDraw.Draw(image)

    def rule(y):
        for x in range(PAD, width - PAD, 18):
            draw.line((x, y, x + 10, y), fill=ink, width=2)

    def middle(y, text, size, weight="Regular"):
        _text(
            draw,
            (width / 2, y),
            text,
            size,
            ink,
            width - 2 * PAD,
            weight,
            align="centre",
        )

    middle(48, (look["title"] or "Wrapped").upper(), 52, "Bold")
    middle(116, report["label"].upper(), 26)
    y = 156
    if look["show_name"]:
        middle(y, "SERVED TO " + report["user"].upper(), 24)
        y += line
    total = 0
    for section in report["sections"]:
        y += 14
        rule(y)
        y += 14
        _text(
            draw, (PAD, y), section["title"].upper(), 28, ink, width - 2 * PAD, "Bold"
        )
        y += line
        for i, row in enumerate(section["rows"], section.get("from", 0) + 1):
            used = 0
            if str(row["value"]):
                used = _text(
                    draw, (width - PAD, y), row["value"], 24, ink, 260, align="right"
                )
            name = row["name"] + (f" - {row['sub']}" if row["sub"] else "")
            _text(
                draw, (PAD, y), f"{i:02d} {name}", 24, ink, width - 2 * PAD - used - 20
            )
            y += line
            total += 1
    y += 14
    rule(y)
    middle(y + 20, f"ITEM COUNT: {total}", 28, "Bold")
    middle(y + 66, "THANK YOU FOR LISTENING", 24)
    x = PAD + 80
    for char in (report["label"] + report["user"]) * 6:
        bar = 2 + ord(char) % 4
        if x + bar > width - PAD - 80:
            break
        draw.rectangle((x, y + 112, x + bar, y + 176), fill=ink)
        x += bar + 3
    return image.crop((0, 0, width, min(y + 220, image.height)))


def festival(report, look, art, hero=None):
    """Draw a line-up: the more you played them, the bigger the name."""
    width, height = WIDTH, HEIGHT
    names = _rows(report, "top_artists")
    image = _canvas(width, height, look, _lead(report, art, hero))
    draw = ImageDraw.Draw(image)
    _, _, _, ink, quiet, accent = look["colors"]
    room = width - 2 * PAD

    def middle(y, text, size, fill, weight="Bold"):
        _text(draw, (width / 2, y), text, size, fill, room, weight, align="centre")

    who = f"{report['user']}'s " if look["show_name"] else ""
    middle(PAD, look["title"] or f"{who}festival".upper(), 68, ink, "ExtraBold")
    middle(PAD + 92, report["label"], 32, accent)
    days = [d for d in (names[:8], names[8:20], names[20:]) if d]
    step = (height - 220) // max(len(days), 1)
    for day, acts in enumerate(days, 1):
        y = 200 + (day - 1) * step
        end = y + step - 16
        middle(y, f"DAY {day}", 28, accent)
        middle(y + 48, acts[0]["name"], 104 if day == 1 else 68, ink, "ExtraBold")
        y += 180 if day == 1 else 140
        line, size = [], 56 if day == 1 else 40
        for row in [*acts[1:], None]:
            text = "  *  ".join([*line, row["name"]] if row else line)
            full = (
                row is None
                or draw.textlength(text, font=_font(size, "Bold", text)) > room
            )
            if line and full and y + size < end:
                middle(y, "  *  ".join(line), size, ink if day == 1 else quiet)
                y += int(size * 1.5)
                line, size = [], max(size - 4, 28)
            if row:
                line.append(row["name"])
    return image


def iceberg(report, look, art, hero=None):  # noqa: ARG001
    """Put well known artists above the water and obscure ones below."""
    _, bottom, panel, ink, _, accent = look["colors"]
    tiers = _rows(report, "iceberg")
    image = _gradient(WIDTH, HEIGHT, look["colors"])
    draw = ImageDraw.Draw(image)
    step = (HEIGHT - 190) // max(len(tiers), 1)
    deep, low = ImageColor.getrgb(panel), ImageColor.getrgb(bottom)
    head = look["title"] or "Your iceberg"
    _text(draw, (PAD, 40), head, 64, ink, WIDTH - 2 * PAD, "ExtraBold")
    _text(draw, (PAD, 126), report["label"], 30, accent, WIDTH - 2 * PAD, "Bold")
    for i, row in enumerate(tiers):
        y = 190 + i * step
        mix = i / max(len(tiers) - 1, 1)
        shade = tuple(round(a + (b - a) * mix) for a, b in zip(deep, low, strict=True))
        draw.rectangle((0, y, WIDTH, y + step), fill=shade)
        draw.line((0, y, WIDTH, y), fill=accent, width=8 if i == 1 else 2)
        _text(draw, (PAD, y + 16), row["name"].upper(), 30, accent, WIDTH - PAD, "Bold")
        font, lines, size = share_card._fit(
            draw, row["sub"], "Regular", (WIDTH - 2 * PAD, step - 64), (40, 20)
        )
        for k, words in enumerate(lines):
            text = " ".join(word for word, _ in words)
            at = (PAD, y + 60 + k * size * 1.28)
            share_card._put(draw, at, text, font, fill=ink)
    if not tiers:
        _text(draw, (PAD, 240), "No listener counts here.", 34, ink, WIDTH - PAD)
    return image


def spotlight(section, report, look, art, hero=None):
    """Fill the frame with the number one of one list."""
    width, height = WIDTH, HEIGHT
    pt, _pb, pl, pr = _pads(look)
    avail_w = width - pl - pr
    row = next(r for r in section["rows"] if r["art"])
    if look.get("pictures", True):
        own, picture = art.lead()
        if hero is not None or not own:
            picture = hero or art(row["art"])
        image = _canvas(width, height, {**look, "blur": True}, picture)
    else:
        picture = None
        image = _gradient(width, height, look["colors"])
    draw = ImageDraw.Draw(image)
    _, _, _, ink, quiet, accent = look["colors"]
    side = min(avail_w, height - pt - 440)
    _paste_rounded(
        image,
        _tile(picture, row["name"], side, look["colors"]),
        (pl + (avail_w - side) // 2, pt + 90),
        look.get("tile_radius", 0),
        look.get("border", 0),
        accent,
    )
    head = look["title"] or f"{section['title']}: number one  /  {report['label']}"
    _text(draw, (pl, pt), head, _sz(40, look), accent, avail_w, "Bold")
    y = pt + 120 + side
    _text(draw, (pl, y), row["name"], _sz(64, look), ink, avail_w, "ExtraBold")
    _text(draw, (pl, y + 90), row["sub"], _sz(34, look), quiet, avail_w)
    _text(
        draw,
        (pl, y + 140),
        row["value"],
        _sz(34, look),
        accent,
        avail_w,
        "Bold",
    )
    _footer(draw, look)
    return image


def _pictured(section):
    return any(row["art"] for row in section["rows"])


def pages(report, look, art, hero=None):
    """Return one 9:16 page maker for every page: all that was picked is drawn."""
    sections = [s for s in report["sections"] if s["rows"]]
    report = {**report, "sections": sections}
    layout = look["layout"]
    if layout == "receipt":
        slips = _slips(sections)
        return [partial(receipt, {**report, "sections": s}, look) for s in slips]
    if layout == "poster" or not sections:
        return poster(report, look, art, hero)
    if layout == "collage":
        own = [s for s in sections if _pictured(s)]
        made = [partial(collage, s, report, look, art) for s in own]
    elif layout == "spotlight":
        own = [s for s in sections if _pictured(s)]
        made = [partial(spotlight, s, report, look, art, hero) for s in own]
    else:
        key, draw = {
            "festival": ("top_artists", festival),
            "iceberg": ("iceberg", iceberg),
        }[layout]
        own = [s for s in sections if s["key"] == key]
        made = [partial(draw, report, look, art, hero)] if own else []
    rest = [s for s in sections if s not in own]
    if rest:
        more = {**report, "sections": rest}
        made += poster(more, look, art, hero, lead=not made)
    return made


def png(report, look, art, hero=None, page=1):
    """Return the PNG bytes of one page."""
    family = "mono" if look["layout"] == "receipt" else look["font"] or "sans"
    token = share_card._FAMILY.set(family)
    try:
        made = pages(report, look, art, hero)
        if not 1 <= page <= len(made):
            msg = f"page must be between 1 and {len(made)}"
            raise BadWrappedError(msg)
        image = _story(made[page - 1](), look)
    finally:
        share_card._FAMILY.reset(token)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
