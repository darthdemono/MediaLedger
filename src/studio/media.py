"""Shared art/cover resolver and safe per-user media storage for Studio."""

from app import wrapped_art

CACHE = wrapped_art.CACHE
THUMB = wrapped_art.THUMB
Art = wrapped_art.Art
chosen = wrapped_art.chosen
change = wrapped_art.change
key = wrapped_art.key

__all__ = ["CACHE", "THUMB", "Art", "change", "chosen", "key"]
