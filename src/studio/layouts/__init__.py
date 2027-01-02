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
