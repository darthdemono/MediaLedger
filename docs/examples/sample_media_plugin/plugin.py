"""Reference template media-service plugin for MediaLedger.

Replace the sample lists below with HTTP calls to your media server using
``credentials["url"]`` and ``credentials["api_key"]``.
"""


def list_library(params=None, credentials=None):  # noqa: ARG001
    """Return owned/available media rows with at least ``id`` and ``title``."""
    return [{"id": "sample-1", "title": "Sample Film", "kind": "movie"}]


def pull_progress(params=None, credentials=None):  # noqa: ARG001
    """Return remote playback/reading progress rows."""
    return [{"id": "sample-1", "progress": 100, "completed": True}]


def push_progress(params=None, credentials=None):  # noqa: ARG001
    """Accept a local progress update and confirm sync."""
    return {"ok": True, "item_id": (params or {}).get("id")}


def now_playing(params=None, credentials=None):  # noqa: ARG001
    """Return currently active sessions with at least ``title``."""
    return [{"title": "Sample Film", "state": "playing"}]


def fetch_art(params=None, credentials=None):  # noqa: ARG001
    """Return optional cover art bytes or URL metadata."""
    return {"url": ""}


def search(params=None, credentials=None):  # noqa: ARG001
    """Search the remote media server."""
    query = (params or {}).get("q", "Sample")
    return [{"id": "sample-1", "title": f"{query} Result"}]
