"""API key scopes, the caller record and the decorator that enforces scopes."""

from functools import wraps
from typing import NamedTuple

from django.http import JsonResponse
from django.middleware.csrf import CsrfViewMiddleware

SCOPES = (
    "listens:submit",
    "listens:read",
    "videos:submit",
    "videos:read",
    "games:submit",
    "games:read",
    "library:read",
    "library:write",
    "profile:read",
    "keys:manage",
    "webhook:write",
)
DEFAULT_SCOPES = ("listens:submit", "listens:read")
# (scope, group, label, description) for the settings UI and documentation.
SCOPE_INFO = (
    (
        "listens:submit",
        "Music",
        "Submit listens",
        "Send plays and now-playing updates via ListenBrainz/Koito or Last.fm.",
    ),
    (
        "listens:read",
        "Music",
        "Read listens",
        "Read listen history, stats, now-playing, export, and Homepage summary.",
    ),
    (
        "videos:submit",
        "Video",
        "Submit video playback",
        "Push live movie, show, anime, or video heartbeats to /api/v1/playback/.",
    ),
    (
        "videos:read",
        "Video",
        "Read video playback",
        "Read active movie, show, anime, and video playback from /api/v1/playback/.",
    ),
    (
        "games:submit",
        "Games",
        "Submit playing game",
        "Send live game heartbeats to /ml/games/playing.",
    ),
    (
        "games:read",
        "Games",
        "Read tracked games",
        "List tracked game titles via /ml/games/titles for watchers.",
    ),
    (
        "library:read",
        "Library",
        "Read library",
        "Read items, journal entries, and search your library.",
    ),
    (
        "library:write",
        "Library",
        "Write library",
        "Add, edit, or delete library items, entries, and metadata.",
    ),
    (
        "profile:read",
        "Account",
        "Read profile",
        "Inspect account username, key metadata, and granted scopes.",
    ),
    (
        "keys:manage",
        "Account",
        "Manage keys",
        "Create, rename, or revoke API keys.",
    ),
    (
        "webhook:write",
        "Account",
        "Webhooks",
        "Trigger incoming webhook endpoints for your account.",
    ),
)
KEY_PRESETS = (
    ("Music player (Lumae / Koito / Navidrome)", ("listens:submit", "listens:read")),
    ("Video player plugin", ("videos:submit", "videos:read")),
    ("PC game watcher", ("games:submit", "games:read")),
    (
        "Full media player plugin",
        (
            "listens:submit",
            "listens:read",
            "videos:submit",
            "videos:read",
            "games:submit",
            "games:read",
        ),
    ),
    ("Read-only stats", ("listens:read", "library:read", "profile:read")),
)
# Legacy User.token grants everything except managing keys.
LEGACY_SCOPES = tuple(scope for scope in SCOPES if scope != "keys:manage")
# Opens the two calendar feeds and nothing else. Kept out of SCOPES so it cannot be
# mixed with other scopes or granted through the API or command.
CALENDAR_SCOPE = "calendar:read"
SAFE_METHODS = ("GET", "HEAD", "OPTIONS", "TRACE")


class Caller(NamedTuple):
    """The caller: user, granted scopes, and the ApiKey (None for session or legacy)."""

    user: object
    scopes: list
    key: object


def requires_scope(scope):
    """Return a decorator letting through only requests whose credentials grant scope.

    A logged-in session passes any scope; unsafe methods then must carry a CSRF token.
    Missing credentials give 401, a missing scope gives 403 naming the scope.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            from apikeys.auth import log_auth_failure, resolve  # noqa: PLC0415

            caller = resolve(request)
            if caller is None:
                if not request.user.is_authenticated:
                    log_auth_failure(request)
                    return JsonResponse(
                        {"error": "authentication required"}, status=401
                    )
                if request.method not in SAFE_METHODS:
                    rejected = CsrfViewMiddleware(lambda _req: None).process_view(
                        request, lambda _req: None, args, kwargs
                    )
                    if rejected is not None:
                        return rejected
                caller = Caller(request.user, list(SCOPES), None)
            elif scope not in caller.scopes:
                return JsonResponse(
                    {"error": "missing scope", "scope": scope}, status=403
                )
            request.api_caller = caller
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
