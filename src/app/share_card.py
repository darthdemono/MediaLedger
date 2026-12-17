"""Draw the 1:1 share card: cover, big stars and a big comment, as a PNG."""

import io
import logging
import math
import re
from decimal import Decimal
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from app import formatters

logger = logging.getLogger(__name__)

SIZE = 1080
MARGIN = 64
FONTS = Path(__file__).resolve().parent.parent / "static" / "fonts"
GOLD = (255, 196, 40, 255)
STARS = 5
DIM = (255, 255, 255, 50)
GREY = (170, 176, 184)
SPOILER = (96, 104, 118)
ELLIPSIS, BULLET, DOT = chr(0x2026), chr(0x2022), chr(0xB7)
SUFFIX = {
    formatters.TEN: "/10",
    formatters.TEN_DECIMAL: "/10",
    formatters.FIVE: "/5",
    formatters.HUNDRED: "/100",
}
MAX_COVER_BYTES = 8_000_000


def _font(name, size):
    return ImageFont.truetype(str(FONTS / f"NotoSans-{name}.ttf"), size)


def _plain(text):
    """Turn the Markdown of a comment into plain paragraphs."""
    text = re.sub(r"```[\s\S]*?```", "", str(text or "").replace("\r", ""))
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}(#{1,6}|>)\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*+]\s+", BULLET + " ", text, flags=re.MULTILINE)
    text = re.sub(r"(\*\*|__|\*|`)", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _tokens(para, hide):
    """Split into (word, hidden) pairs; ||x|| is hidden, a lone || stays text."""
    parts = para.split("||") if hide else [para]
    pairs = (len(parts) - 1) // 2
    if pairs == 0:
        segs = [(para, False)]
    else:
        segs = [(parts[0], False)]
        for i in range(1, 2 * pairs, 2):
            segs += [(parts[i], True), (parts[i + 1], False)]
        tail = "".join("||" + p for p in parts[2 * pairs + 1 :])
        segs += [(tail, False)] if tail else []
    return [(w, h) for text, h in segs for w in text.split(" ") if w]


def _width(draw, tokens, font):
    space = draw.textlength(" ", font=font)
    return sum(draw.textlength(w, font=font) for w, _ in tokens) + space * max(
        len(tokens) - 1, 0
    )


def _wrap(draw, text, font, width, hide):
    """Split text into lines of (word, hidden) no wider than width."""
    lines = []
    for para in text.split("\n"):
        line = []
        for token in _tokens(para, hide):
            if _width(draw, [*line, token], font) <= width:
                line.append(token)
                continue
            if line:
                lines.append(line)
            rest, hidden = token
            while draw.textlength(rest, font=font) > width:  # CJK or a huge word
                cut = len(rest)
                while cut > 1 and draw.textlength(rest[:cut], font=font) > width:
                    cut -= 1
                lines.append([(rest[:cut], hidden)])
                rest = rest[cut:]
            line = [(rest, hidden)]
        lines.append(line)
    return lines


def _fit(draw, text, name, box, sizes, spacing=1.28, *, hide=False):
    """Return (font, lines, size) at the biggest size whose wrapped text fits."""
    (width, height), (biggest, smallest) = box, sizes
    for size in range(biggest, smallest - 1, -2):
        font = _font(name, size)
        lines = _wrap(draw, text, font, width, hide)
        if len(lines) * size * spacing <= height:
            return font, lines, size
    font = _font(name, smallest)
    room = max(int(height // (smallest * spacing)), 1)
    lines = _wrap(draw, text, font, width, hide)[:room]
    last = lines[-1]
    while last and _width(draw, [*last, (ELLIPSIS, False)], font) > width:
        last.pop()
    last.append((ELLIPSIS, False))
    return font, lines, smallest


def _draw_line(draw, xy, line, font, size):
    """Draw words; a run of hidden words becomes one grey bar, never leaking text."""
    x, y = xy
    space = draw.textlength(" ", font=font)
    run = None  # x where the current hidden run started
    for i, (word, hidden) in enumerate(line):
        length = draw.textlength(word, font=font)
        if hidden and run is None:
            run = x
        if not hidden:
            draw.text((x, y), word, font=font, fill="white")
        x += length + space
        if run is not None and (i + 1 == len(line) or not line[i + 1][1]):
            draw.rounded_rectangle(
                (run, y + size * 0.2, x - space, y + size * 1.02),
                size * 0.18,
                fill=SPOILER,
            )
            run = None


def _fetch_cover(url):
    """Download the cover; None when it is missing or unreadable."""
    if not str(url).startswith(("http://", "https://")):
        return None
    try:
        response = requests.get(url, timeout=8, stream=True)
        response.raise_for_status()
        data = response.raw.read(MAX_COVER_BYTES + 1, decode_content=True)
        if len(data) > MAX_COVER_BYTES:
            return None
        return Image.open(io.BytesIO(data)).convert("RGB")
    except (requests.RequestException, OSError, ValueError):
        logger.warning("Share card: cover not usable: %s", url)
        return None


def _background(cover):
    if cover is None:
        return Image.new("RGB", (SIZE, SIZE), (31, 35, 40))
    scale = SIZE / min(cover.size)
    big = cover.resize(
        (math.ceil(cover.width * scale), math.ceil(cover.height * scale))
    )
    left, top = (big.width - SIZE) // 2, (big.height - SIZE) // 2
    big = big.crop((left, top, left + SIZE, top + SIZE)).filter(
        ImageFilter.GaussianBlur(40)
    )
    return ImageEnhance.Brightness(big).enhance(0.3)


def _rounded_mask(size, radius):
    mask = Image.new("L", (size[0] * 4, size[1] * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, mask.width - 1, mask.height - 1), radius * 4, fill=255
    )
    return mask.resize(size, Image.Resampling.LANCZOS)


def _star_points(cx, cy, outer):
    inner = outer * 0.42
    return [
        (
            cx + (outer if i % 2 == 0 else inner) * math.sin(i * math.pi / 5),
            cy - (outer if i % 2 == 0 else inner) * math.cos(i * math.pi / 5),
        )
        for i in range(10)
    ]


def _stars(score, size):
    """Five stars filled to score/2 in half steps, drawn smooth at 4x."""
    gap, k = size // 7, 4
    width = STARS * size + (STARS - 1) * gap
    dim = Image.new("RGBA", (width * k, size * k), (0, 0, 0, 0))
    full = Image.new("RGBA", dim.size, (0, 0, 0, 0))
    for i in range(STARS):
        pts = _star_points(
            (i * (size + gap) + size / 2) * k, size * k / 2, size * k / 2
        )
        ImageDraw.Draw(dim).polygon(pts, fill=DIM)
        ImageDraw.Draw(full).polygon(pts, fill=GOLD)
    value = math.floor(float(Decimal(str(score)) / 2) * 2 + 0.5) / 2
    whole = int(value)
    cut = (
        width
        if whole >= STARS
        else whole * (size + gap) + (size / 2 if value > whole else 0)
    )
    mask = Image.new("L", dim.size, 0)
    ImageDraw.Draw(mask).rectangle((0, 0, cut * k, size * k), fill=255)
    dim.paste(full, (0, 0), mask)
    return dim.resize((width, size), Image.Resampling.LANCZOS)


def filename(media, user):
    """Return a readable download name such as Title (Year) - 9 of 10.png."""
    item = media.item
    name = re.sub(r'[\\/:*?"<>|]+', " ", item.title).strip() or "card"
    if getattr(item, "season_number", None) is not None and not getattr(
        item, "episode_number", None
    ):
        name += f" S{item.season_number}"
    year = getattr(item, "release_year", None)
    if year:
        name += f" ({year})"
    scale = getattr(user, "rating_scale", formatters.TEN)
    scored = media.score is not None and (not user.hide_zero_rating or media.score > 0)
    if scored and scale in SUFFIX:
        name += f" - {formatters.display(media.score, scale)} of {SUFFIX[scale][1:]}"
    return f"{name}.png"


def render(media, user):
    """Return the share card of one tracked item as PNG bytes."""
    item = media.item
    cover = _fetch_cover(item.image)
    canvas = _background(cover).convert("RGBA")
    draw = ImageDraw.Draw(canvas)
    comment = _plain(media.notes)
    scale = getattr(user, "rating_scale", formatters.TEN)
    scored = media.score is not None and (not user.hide_zero_rating or media.score > 0)

    cover_w, cover_h = 280, 420
    top = MARGIN if comment else (SIZE - cover_h) // 2 - 30
    if cover is not None:
        thumb = cover.resize((cover_w, cover_h), Image.Resampling.LANCZOS).convert(
            "RGBA"
        )
        canvas.paste(thumb, (MARGIN, top), _rounded_mask((cover_w, cover_h), 22))
    else:
        draw.rounded_rectangle(
            (MARGIN, top, MARGIN + cover_w, top + cover_h), 22, fill=(62, 69, 77)
        )

    left = MARGIN + cover_w + 40
    width = SIZE - MARGIN - left
    title = item.title
    if getattr(item, "season_number", None) is not None and not getattr(
        item, "episode_number", None
    ):
        title = f"{title} {DOT} S{item.season_number}"
    tfont, tlines, tsize = _fit(draw, title, "ExtraBold", (width, 190), (66, 34), 1.15)
    y = top
    for line in tlines:
        _draw_line(draw, (left, y), line, tfont, tsize)
        y += int(tsize * 1.15)
    meta = [
        str(getattr(item, "release_year", "") or ""),
        str(item.media_type).replace("_", " ").title(),
        str(media.status or ""),
    ]
    draw.text(
        (left, y + 14),
        f"  {DOT}  ".join(p for p in meta if p),
        font=_font("Regular", 30),
        fill=(190, 196, 204),
    )
    if scored:
        y = top + cover_h - 160
        canvas.alpha_composite(_stars(media.score, 70), (left, y))
        label = formatters.display(media.score, scale) + SUFFIX.get(scale, "")
        draw.text((left, y + 80), label, font=_font("ExtraBold", 84), fill=GOLD)

    if comment:
        box = (MARGIN, top + cover_h + 44, SIZE - MARGIN, SIZE - MARGIN - 56)
        panel = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(panel).rounded_rectangle(box, 28, fill=(0, 0, 0, 120))
        canvas.alpha_composite(panel)
        pad = 36
        font, lines, size = _fit(
            draw,
            comment,
            "Bold",
            (box[2] - box[0] - 2 * pad, box[3] - box[1] - 2 * pad),
            (150, 26),
            hide=True,
        )
        inner = box[3] - box[1] - 2 * pad
        y = box[1] + pad + max(0, (inner - len(lines) * int(size * 1.28)) // 2)
        for line in lines:
            _draw_line(draw, (box[0] + pad, y), line, font, size)
            y += int(size * 1.28)

    foot, fy = _font("Regular", 28), SIZE - MARGIN - 30
    draw.text(
        (MARGIN, fy), f"@{user.username}  {DOT}  MediaLedger", font=foot, fill=GREY
    )
    when = media.end_date or media.start_date
    if when:
        text = when.strftime("%d %b %Y")
        draw.text(
            (SIZE - MARGIN - draw.textlength(text, font=foot), fy),
            text,
            font=foot,
            fill=GREY,
        )
    out = io.BytesIO()
    canvas.convert("RGB").save(out, "PNG", optimize=True)
    return out.getvalue()
