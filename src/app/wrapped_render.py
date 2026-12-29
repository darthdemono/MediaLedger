"""Draw a Wrapped report: poster, collage, receipt, lineup, iceberg. All 9:16."""

import colorsys
import io
import math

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
PAD = 48
MAX_HEIGHT = 12000  # receipt only; it is scaled into the story after
BARS = {"clock", "weekday", "ratings"}
RANKED = ("top_", "late", "disc", "best", "oldest")
ROW = 84
PLAIN_ROW = 72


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

    accent = str(params.get("accent") or "").lstrip("#")
    hexed = len(accent) == 6 and all(c in "0123456789abcdefABCDEF" for c in accent)  # noqa: PLR2004
    if accent and not hexed:
        msg = "accent must be a hex colour such as bac964"
        raise BadWrappedError(msg)
    colors = list(THEMES[pick("theme", tuple(THEMES), "dark")])
    if accent:
        colors[5] = "#" + accent
    return {
        "layout": pick("layout", LAYOUTS, "poster"),
        "colors": colors,
        "blur": pick("bg", ("theme", "cover"), "theme") == "cover",
        "font": pick("font", ("", *share_card.FONT_CHOICES), ""),
        "title": str(params.get("title") or "")[:60],
        "show_name": on("show_name", "1"),
        "thumbs": on("thumbs", "1"),
        "cols": number(params, "cols", 3, 1, 10),
        "rows": number(params, "rows", 5, 1, 10),
        "kind": params.get("kind") or "top_albums",
        "names": on("names", "1"),
        "counts": on("counts", "0"),
        "order": pick("order", ORDERS, "rank"),
        "fill": pick("fill", FILLS, "row"),
        "gap": number(params, "gap", 0, 0, 40),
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


def _lead(report, art, hero):
    if hero is not None:
        return hero
    for section in report["sections"]:
        for row in section["rows"][:3]:
            if row["art"] and (found := art(row["art"])) is not None:
                return found
    return None


def _height(section, look):
    if section["key"] in BARS:
        return 300
    if section["key"] == "totals":
        return 80 + math.ceil(len(section["rows"]) / 2) * 104
    return 80 + sum(
        ROW if row["art"] and look["thumbs"] else PLAIN_ROW for row in section["rows"]
    )


def _bars(draw, rows, x, y, width, colors):
    top = max((row["value"] for row in rows), default=1) or 1
    step = width / max(len(rows), 1)
    for i, row in enumerate(rows):
        left = x + i * step
        tall = 170 * row["value"] / top
        draw.rectangle(
            (left + 1, y + 170 - tall, left + step - 3, y + 170), fill=colors[5]
        )
        short = len(rows) > 7  # noqa: PLR2004
        if not short or i % 6 == 0:
            name = row["name"][:2] if short else row["name"][:3]
            draw.text((left + 1, y + 178), name, font=_font(20), fill=colors[4])


def _block(image, draw, section, box, look, art):
    """Draw one section in a panel at box = (x, y, width, height)."""
    x, y, width, height = box
    _, _, panel, ink, quiet, accent = look["colors"]
    draw.rounded_rectangle((x, y, x + width, y + height - 16), 24, fill=panel)
    _text(draw, (x + 24, y + 18), section["title"], 32, accent, width - 48, "Bold")
    y += 72
    rows = section["rows"]
    if section["key"] in BARS:
        _bars(draw, rows, x + 24, y, width - 48, look["colors"])
        return
    if section["key"] == "totals":
        half = (width - 48) // 2
        for i, row in enumerate(rows):
            left, top = x + 24 + (i % 2) * half, y + (i // 2) * 104
            used = _text(
                draw, (left, top), row["value"], 46, ink, half - 8, "ExtraBold"
            )
            if row["move"] and used < half - 90:
                _text(draw, (left + used + 8, top + 20), row["move"], 22, accent, 90)
            _text(draw, (left, top + 58), row["name"], 24, quiet, half - 8)
        return
    place = 0
    edge = x + width - 24
    for row in rows:
        thumb = bool(row["art"]) and look["thumbs"]
        left = x + 24
        counted = row["art"] or section["key"] == "top_genres"
        if section["key"].startswith(RANKED) and counted:
            place += 1
            _text(draw, (left, y + 16), place, 30, quiet, 48, "Bold")
            left += 50
        if thumb:
            image.paste(
                _tile(art(row["art"]), row["name"], 68, look["colors"]), (left, y)
            )
            left += 84
        # the name gets the whole line; numbers sit beside the second one
        second = " ".join(str(t) for t in (row["value"], row["move"]) if t != "")
        _text(draw, (left, y + 2), row["name"], 30, ink, edge - left, "Bold")
        used = 0
        if second:
            used = _text(draw, (edge, y + 40), second, 22, accent, 240, align="right")
        if row["sub"]:
            _text(draw, (left, y + 40), row["sub"], 23, quiet, edge - left - used - 16)
        y += ROW if thumb else PLAIN_ROW


def _columns(sections, look, width, columns, top):
    """Place each section in the shortest column; return places and the height."""
    wide = (width - 2 * PAD - 16 * (columns - 1)) // columns
    bottoms, places = [top] * columns, []
    for section in sections:
        column = bottoms.index(min(bottoms))
        tall = _height(section, look)
        box = (PAD + column * (wide + 16), bottoms[column], wide, tall)
        places.append((section, box))
        bottoms[column] += tall
    return places, max(bottoms) + PAD


def poster(report, look, art, hero=None):
    """Sections in columns under a title, always filling a 9:16 frame."""
    _, _, _, ink, quiet, accent = look["colors"]
    cover = _lead(report, art, hero)
    sections = report["sections"]
    start = PAD + 184
    side = 460 if cover is not None else 0
    # more sections get a wider sheet (more columns), shrunk to fit afterwards
    for columns in range(1 if len(sections) < 2 else 2, 7):  # noqa: PLR2004
        width = max(WIDTH, columns * 500 + 2 * PAD)
        height = width * HEIGHT // WIDTH
        top = start + (side + 24 if side else 0)
        places, need = _columns(sections, look, width, columns, top)
        if need > height and side:
            places, need = _columns(sections, look, width, columns, start)
            if need <= height:
                top, side = start, 0
        if need <= height:
            break
    height = max(height, need)
    if side and need < height:
        # spare room goes to the lead picture
        side = min(side + height - need, WIDTH - 2 * PAD)
        places, need = _columns(sections, look, width, columns, start + side + 24)
    image = _canvas(width, height, look, cover)
    draw = ImageDraw.Draw(image)
    title = look["title"] or "Wrapped"
    _text(draw, (PAD, PAD), title, 76, ink, width - 2 * PAD, "ExtraBold")
    line = report["label"] + (f"  /  {report['user']}" if look["show_name"] else "")
    _text(draw, (PAD, PAD + 96), line, 34, accent, width - 2 * PAD, "Bold")
    draw.rectangle((PAD, PAD + 148, PAD + 120, PAD + 154), fill=accent)
    if side:
        image.paste(
            _tile(cover, "W", side, look["colors"]), ((width - side) // 2, start)
        )
    for section, box in places:
        _block(image, draw, section, box, look, art)
    if not sections:
        _text(
            draw, (PAD, top), "Nothing logged in this period.", 36, quiet, width - PAD
        )
    return image


def _cells(cols, rows, fill):
    cells = [(c, r) for r in range(rows) for c in range(cols)]
    if fill == "column":
        cells.sort()
    elif fill == "diagonal":
        cells.sort(key=lambda cell: (cell[0] + cell[1], cell[1]))
    return cells


def collage(report, look, art, hero=None):  # noqa: ARG001
    """Lay out a grid of covers, with or without names and counts."""
    cols, rows = look["cols"], look["rows"]
    side = min(360, 2160 // max(cols, rows))
    gap = look["gap"]
    items = [r for r in _rows(report, look["kind"]) if r["art"]][: cols * rows]
    tiles = [(r, _tile(art(r["art"]), r["name"], side, look["colors"])) for r in items]
    if look["order"] != "rank":

        def key(pair):
            r, g, b = (v / 255 for v in ImageStat.Stat(pair[1]).mean[:3])
            hue, _, value = colorsys.rgb_to_hsv(r, g, b)
            return hue if look["order"] == "colour" else -value

        tiles.sort(key=key)
    width = cols * side + (cols + 1) * gap
    height = rows * side + (rows + 1) * gap
    image = Image.new("RGB", (width, height), look["colors"][0])
    cells = _cells(cols, rows, look["fill"])
    for (col, line), (row, tile) in zip(cells, tiles, strict=False):
        label = [row["name"], row["sub"]] if look["names"] else []
        if look["counts"]:
            label.append(row["value"])
        label = [t for t in label if t]
        if label:
            size = max(side // 18, 11)
            tall = len(label) * (size + 6) + 10
            shade = tile.crop((0, side - tall, side, side))
            tile.paste(ImageEnhance.Brightness(shade).enhance(0.3), (0, side - tall))
            draw = ImageDraw.Draw(tile)
            for i, text in enumerate(label):
                y = side - tall + 4 + i * (size + 6)
                _text(draw, (8, y), text, size, "#ffffff", side - 16, "Bold")
        image.paste(tile, (gap + col * (side + gap), gap + line * (side + gap)))
    return image


def receipt(report, look, art, hero=None):  # noqa: ARG001
    """Print a till receipt, as long as it needs to be."""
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
        for i, row in enumerate(section["rows"], 1):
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


def spotlight(report, look, art, hero=None):
    """Fill the frame with the number one of the first list."""
    width, height = WIDTH, HEIGHT
    sections = report["sections"]
    section = next(
        (s for s in sections if any(r["art"] for r in s["rows"])),
        sections[0] if sections else None,
    )
    row = None
    if section:
        row = next((r for r in section["rows"] if r["art"]), section["rows"][0])
    picture = hero or (art(row["art"]) if row and row["art"] else None)
    image = _canvas(width, height, {**look, "blur": True}, picture)
    draw = ImageDraw.Draw(image)
    _, _, _, ink, quiet, accent = look["colors"]
    if not row:
        _text(draw, (PAD, PAD), "Nothing logged in this period.", 40, ink, width - PAD)
        return image
    side = min(width - 2 * PAD, height - 420)
    image.paste(
        _tile(picture, row["name"], side, look["colors"]), ((width - side) // 2, 160)
    )
    head = look["title"] or f"{section['title']}: number one  /  {report['label']}"
    _text(draw, (PAD, 60), head, 40, accent, width - 2 * PAD, "Bold")
    y = 190 + side
    _text(draw, (PAD, y), row["name"], 64, ink, width - 2 * PAD, "ExtraBold")
    _text(draw, (PAD, y + 90), row["sub"], 34, quiet, width - 2 * PAD)
    _text(draw, (PAD, y + 140), row["value"], 34, accent, width - 2 * PAD, "Bold")
    return image


DRAW = {
    "poster": poster,
    "collage": collage,
    "receipt": receipt,
    "festival": festival,
    "iceberg": iceberg,
    "spotlight": spotlight,
}


def png(report, look, art, hero=None):
    """Return the PNG bytes of one layout."""
    family = "mono" if look["layout"] == "receipt" else look["font"] or "sans"
    token = share_card._FAMILY.set(family)
    try:
        image = _story(DRAW[look["layout"]](report, look, art, hero), look)
    finally:
        share_card._FAMILY.reset(token)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
