"""Shared theme, typography, padding, background, and aspect-ratio schema."""

from app import wrapped_render

THEMES = wrapped_render.THEMES
FONTS = wrapped_render.FONT_FILES if hasattr(wrapped_render, "FONT_FILES") else ()
RATIOS = {
    "square": (1080, 1080),
    "portrait": (1080, 1350),
    "story": (1080, 1920),
    "landscape": (1920, 1080),
}
BG_MODES = ("gradient", "solid", "cover", "blur")


def style(params):
    """Build a normalized look dict with all Wrapped options plus aspect ratio."""
    look = wrapped_render.style(params or {})
    ratio = str((params or {}).get("ratio", "story")).lower()
    look["ratio"] = ratio if ratio in RATIOS else "story"
    look["size"] = RATIOS[look["ratio"]]
    return look
