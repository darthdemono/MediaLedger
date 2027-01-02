"""Shared canvas helpers (backgrounds, panels, rounded tiles, header/footer)."""

from app import wrapped_render

canvas = wrapped_render._canvas
gradient = wrapped_render._gradient
panel = wrapped_render._panel
paste_rounded = wrapped_render._paste_rounded
footer = wrapped_render._footer
pads = wrapped_render._pads
scale = wrapped_render._sc

__all__ = [
    "canvas",
    "footer",
    "gradient",
    "pads",
    "panel",
    "paste_rounded",
    "scale",
]
