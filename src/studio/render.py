"""Unified card renderer applying all Wrapped style knobs to commentary cards."""

import io

from PIL import ImageDraw

from app import formatters, share_card
from studio import canvas, text, theme

_INK_INDEX = 4
_ACCENT_INDEX = 2


def _card_body(media):
    verbatim = getattr(media, "verbatim", False)
    raw = str(getattr(media, "notes", "") or "")
    if not raw.strip():
        return ""
    return raw if verbatim else text.plain_rich(raw, rich=True)


def _draw_header(image, draw, media, user, look, box):
    """Draw optional cover thumbnail, title, metadata, and rating; return body y."""
    x, y, right, cover = box
    item = media.item
    colors = look["colors"]
    ink = colors[_INK_INDEX] if len(colors) > _INK_INDEX else "#ffffff"
    accent = colors[_ACCENT_INDEX] if len(colors) > _ACCENT_INDEX else ink
    avail_w = max(200, right - x)

    if cover is not None:
        thumb = cover.copy()
        thumb.thumbnail(
            (min(canvas.scale(240, look), avail_w // 3), canvas.scale(360, look))
        )
        canvas.paste_rounded(
            image,
            thumb,
            (x, y),
            int(look.get("radius", 16)),
            int(look.get("border", 0)),
            accent,
        )
        hx = x + thumb.width + canvas.scale(28, look)
        hw = max(120, right - hx)
        h_bottom = y + thumb.height
    else:
        hx, hw, h_bottom = x, avail_w, y

    title_str = str(getattr(item, "title", "") or "")
    title_font = text.load_font("Bold", canvas.scale(44, look), title_str)
    cur_y = y
    for line in text.wrap_text(draw, title_str, title_font, hw)[:3]:
        text.draw_line(
            draw, (hx, cur_y), line, title_font, title_font.size, reveal=True, ink=ink
        )
        cur_y += int(canvas.scale(52, look))

    meta_parts = list(getattr(item, "meta", ()) or ())
    year = getattr(item, "release_year", None)
    if year and str(year) not in " ".join(meta_parts):
        meta_parts.append(str(year))
    if meta_parts:
        meta_str = " / ".join(str(p) for p in meta_parts if p)
        meta_font = text.load_font("Regular", canvas.scale(26, look), meta_str)
        draw.text((hx, cur_y + 4), meta_str, font=meta_font, fill=accent)
        cur_y += int(canvas.scale(38, look))

    score = getattr(media, "score", None)
    if score is not None and (
        not getattr(user, "hide_zero_rating", False) or score > 0
    ):
        stars = text.draw_stars(score, canvas.scale(34, look))
        if stars is not None:
            image.paste(stars, (hx, cur_y + 8), stars)
            cur_y += stars.height + 14
        else:
            label = formatters.format_rating(
                score, getattr(user, "rating_scale", formatters.TEN)
            )
            r_font = text.load_font("Bold", canvas.scale(28, look), label)
            draw.text((hx, cur_y + 6), label, font=r_font, fill=accent)
            cur_y += int(canvas.scale(40, look))

    return max(cur_y, h_bottom) + canvas.scale(32, look), ink


def render_comment_card(media, user, params=None, *, cover=None, spoilers=False):
    """Render any review, diary, take, or lyric card with full Wrapped styling."""
    look = theme.style(dict(params or {}))
    width, height = look["size"]
    pt, pb, pl, pr = canvas.pads(look)
    item = media.item
    cover = cover or (
        share_card._fetch_cover(item.image) if getattr(item, "image", "") else None
    )

    image = canvas.canvas(width, height, look, cover)
    canvas.panel(image, ImageDraw.Draw(image), (pl, pt, width - pr, height - pb), look)
    draw = ImageDraw.Draw(image)
    inner = canvas.scale(36, look)
    x, y, right = pl + inner, pt + inner, width - pr - inner
    body_y, ink = _draw_header(image, draw, media, user, look, (x, y, right, cover))

    comment = _card_body(media)
    if comment:
        size = canvas.scale(30, look)
        body_font, lines, step = text.fit_text(
            draw,
            comment,
            "Regular",
            (max(200, right - x), max(120, (height - pb - inner - 56) - body_y)),
            (size, max(18, size - 10)),
        )
        for line in lines:
            if body_y + step > height - pb - inner - 40:
                break
            text.draw_line(
                draw,
                (x, body_y),
                line,
                body_font,
                body_font.size,
                reveal=spoilers,
                ink=ink,
            )
            body_y += step

    canvas.footer(draw, look)
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()
