"""Unified layout registry for Media Studio cards and milestones."""

from types import SimpleNamespace

from studio import render


def _as_media(title, notes="", *, meta=(), release_year=None, score=None, image=""):
    item = SimpleNamespace(
        title=title,
        meta=tuple(meta),
        release_year=release_year,
        image=image,
    )
    return SimpleNamespace(
        item=item,
        notes=notes,
        score=score,
        verbatim=False,
    )


def render_comment(media, user, params=None, *, cover=None, spoilers=False):
    """Render a review, diary, or commentary card."""
    return render.render_comment_card(
        media, user, params=params, cover=cover, spoilers=spoilers
    )


def render_music(
    title,
    notes="",
    user=None,
    params=None,
    *,
    meta=(),
    score=None,
    cover=None,
):
    """Render a music take, moment note, or lyric quote card."""
    media = _as_media(title, notes=notes, meta=meta, score=score)
    return render.render_comment_card(media, user, params=params, cover=cover)


def render_list(title, items, user=None, params=None, *, subtitle="", cover=None):
    """Render a ranked list showcase card."""
    lines = [subtitle] if subtitle else []
    for idx, entry in enumerate(items[:10], start=1):
        lines.append(f"{idx}. {entry}")
    media = _as_media(title, notes="\n".join(lines), meta=(f"{len(items)} items",))
    return render.render_comment_card(media, user, params=params, cover=cover)


def render_milestone(
    title, value, user=None, params=None, *, subtitle="", meta=(), cover=None
):
    """Render a milestone card (franchise completion, year total, streak)."""
    body = f"{value}\n{subtitle}".strip()
    media = _as_media(title, notes=body, meta=meta)
    return render.render_comment_card(media, user, params=params, cover=cover)


LAYOUTS = {
    "comment": render_comment,
    "music": render_music,
    "list": render_list,
    "milestone": render_milestone,
}


def render_layout(layout, user, payload):
    """Dispatch any registered layout from a flat dict schema."""
    renderer = LAYOUTS.get(layout)
    if renderer is None:
        msg = f"Unknown layout: {layout}"
        raise ValueError(msg)
    params = dict(payload or {})
    title = str(params.pop("title", "") or "")
    notes = str(params.pop("notes", "") or "")
    raw_meta = params.pop("meta", ())
    if isinstance(raw_meta, str):
        meta = tuple(x.strip() for x in raw_meta.split(",") if x.strip())
    else:
        meta = tuple(str(x) for x in raw_meta if x)
    if layout == "list":
        raw_items = params.pop("items", ())
        if isinstance(raw_items, str):
            items = [x.strip() for x in raw_items.split(",") if x.strip()]
        else:
            items = [str(x) for x in raw_items if x]
        return renderer(title, items, user=user, params=params, subtitle=notes)
    if layout == "milestone":
        value = str(params.pop("value", "") or "")
        return renderer(
            title, value, user=user, params=params, subtitle=notes, meta=meta
        )
    if layout == "music":
        return renderer(title, notes=notes, user=user, params=params, meta=meta)
    media = _as_media(title, notes=notes, meta=meta)
    return renderer(media, user, params=params)
