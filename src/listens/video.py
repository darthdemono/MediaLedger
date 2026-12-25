"""The story video: a still 9:16 card with timed lyrics scrolling in a fixed box."""

import io
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from app import share_card

SECONDS = (15, 60)
FPS = 30
BOX_HEIGHT = 620
SLIDE = 0.35  # seconds a line takes to scroll into place
SIZE, LINE, GAP, PAD = 46, 58, 26, 36
LIT, UNLIT = 255, 90
TIMEOUT = 50  # the web worker gives up soon after
NOTE = chr(0x266A)  # shown for an instrumental break
# the song file may carry its cover as a second picture: take its sound only
AUDIO = ("-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k")


class VideoError(Exception):
    """ffmpeg could not make the file."""


class NoFfmpegError(VideoError):
    """ffmpeg is not installed here (the Docker image has it)."""


def _need_ffmpeg():
    if not shutil.which("ffmpeg"):
        raise NoFfmpegError


def _layout(lines):
    """Wrap every lyric line; return [(wrapped, font, middle)] down one column."""
    draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    wide = share_card.SIZE - 2 * share_card.MARGIN - 2 * PAD
    out, y = [], 0
    for _at, text in lines:
        font = share_card._font("Bold", SIZE, text)
        wrapped = share_card._wrap(draw, text or NOTE, font, wide)
        height = len(wrapped) * LINE
        out.append((wrapped, font, y + height / 2))
        y += height + GAP
    return out


def _position(lines, at):
    """Return the line sung at this second as a float while it scrolls in."""
    now = 0
    while now + 1 < len(lines) and lines[now + 1][0] <= at:
        now += 1
    if not now:
        return 0.0
    part = min(1.0, max(0.0, (at - lines[now][0]) / SLIDE))
    return now - 1 + part * part * (3 - 2 * part)


def _box(layout, position):
    """Draw the box contents with the line at position in the middle."""
    width = share_card.SIZE - 2 * share_card.MARGIN
    image = Image.new("RGBA", (width, BOX_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    low = int(position)
    high = min(low + 1, len(layout) - 1)
    centre = layout[low][2] + (layout[high][2] - layout[low][2]) * (position - low)
    for index, (wrapped, font, middle) in enumerate(layout):
        y = BOX_HEIGHT / 2 + middle - centre - len(wrapped) * LINE / 2
        near = max(0.0, 1 - abs(index - position))
        alpha = int(UNLIT + (LIT - UNLIT) * near)
        for line in wrapped:
            # lines leaving the box are dropped whole, never sliced
            if PAD / 2 <= y <= BOX_HEIGHT - LINE - PAD / 2:
                share_card._draw_line(
                    draw, (PAD, y), line, font, SIZE, ink=(255, 255, 255, alpha)
                )
            y += LINE
    return image


def still(png, start, seconds, sound=None):
    """Return an MP4 of one card that does not move, with the song from start."""
    _need_ffmpeg()
    seconds = max(SECONDS[0], min(SECONDS[1], seconds))
    tall = f"{share_card.SIZE}:{share_card.STORY_HEIGHT}"
    with tempfile.TemporaryDirectory() as folder:
        card, out = Path(folder) / "card.png", Path(folder) / "story.mp4"
        card.write_bytes(png)
        command = [
            *("ffmpeg", "-loglevel", "error", "-loop", "1"),
            *("-framerate", str(FPS), "-i", str(card)),
        ]
        if sound:
            song = Path(folder) / "song"
            song.write_bytes(sound)
            command += [*("-ss", f"{start:.3f}", "-i", str(song)), *AUDIO]
        command += [
            # a long comment makes the card taller than a story: fit it in
            "-vf",
            f"scale={tall}:force_original_aspect_ratio=decrease,pad={tall}:-1:-1",
            *("-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast"),
            *("-tune", "stillimage", "-pix_fmt", "yuv420p"),
            *("-movflags", "+faststart", str(out)),
        ]
        try:
            subprocess.run(command, check=True, timeout=TIMEOUT)  # noqa: S603
        except (OSError, subprocess.SubprocessError) as error:
            raise VideoError(type(error).__name__) from error
        return out.read_bytes()


def render(media, user, lines, start, seconds, *, cover=None, font="", sound=None):  # noqa: PLR0913
    """Return the MP4 bytes: seconds of video from the start second of the song.

    sound is the whole song file; the same stretch of it is mixed in.
    """
    seconds = max(SECONDS[0], min(SECONDS[1], seconds))
    media.lyric_box = BOX_HEIGHT
    png = share_card.render(media, user, cover=cover, font=font, story=True)
    base = Image.open(io.BytesIO(png)).convert("RGBA")
    family = font if font in share_card.FONT_CHOICES else user.card_font
    token = share_card._FAMILY.set(family)
    try:
        layout = _layout(lines)
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "story.mp4"
            song = None
            if sound:
                song = Path(folder) / "song"
                song.write_bytes(sound)
            _encode(out, base, media.box_top, lines, layout, start, seconds, song)
            return out.read_bytes()
    finally:
        share_card._FAMILY.reset(token)


def _encode(out, base, top, lines, layout, start, seconds, song):  # noqa: PLR0913, PLR0917
    """Pipe the frames to ffmpeg; a frame is drawn only when the box moves."""
    command = [
        *("ffmpeg", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24"),
        *("-s", f"{base.width}x{base.height}", "-r", str(FPS), "-i", "-"),
    ]
    if song:
        command += [
            *("-ss", f"{start:.3f}", "-i", str(song)),
            *AUDIO,
            *("-t", str(seconds)),
        ]
    command += [
        *("-c:v", "libx264", "-preset", "ultrafast", "-crf", "23"),
        *("-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)),
    ]
    _need_ffmpeg()
    try:
        with subprocess.Popen(command, stdin=subprocess.PIPE) as ffmpeg:  # noqa: S603
            last, frame = None, b""
            for number in range(seconds * FPS):
                position = round(_position(lines, start + number / FPS), 3)
                if position != last:
                    page = base.copy()
                    page.alpha_composite(
                        _box(layout, position), (share_card.MARGIN, top)
                    )
                    last, frame = position, page.convert("RGB").tobytes()
                ffmpeg.stdin.write(frame)
            ffmpeg.stdin.close()
            if ffmpeg.wait(timeout=TIMEOUT):
                msg = "ffmpeg failed"
                raise VideoError(msg)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise VideoError(type(error).__name__) from error
