"""Shared PNG, ZIP, JSON, CSV, Story, and MP4 export helpers for Studio."""

import io
import json
import zipfile

from listens import video


def png_bytes(image):
    """Encode a PIL image to RGB PNG bytes."""
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def zip_bundle(named_files):
    """Pack iterable of (filename, bytes) into an in-memory ZIP archive."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in named_files:
            zf.writestr(name, data)
    return buf.getvalue()


def json_bytes(payload):
    """Serialize a dict/list report cleanly as UTF-8 JSON bytes."""
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode()


def still_video(png, start=0, seconds=5, sound=None):
    """Encode a single PNG slide to MP4 via the shared ffmpeg video pipeline."""
    return video.still(png, start, seconds, sound=sound)
