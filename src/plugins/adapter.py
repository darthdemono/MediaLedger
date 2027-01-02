"""Media Service Plugin Contract shared by user plugins and built-in adapters.

A media-service plugin declares its capabilities in its manifest and implements
any subset of MEDIA_SERVER_HOOKS inside the existing plugins.host sandbox.
"""

from plugins import host

MEDIA_SERVER_HOOKS = (
    "list_library",
    "pull_progress",
    "push_progress",
    "now_playing",
    "fetch_art",
    "search",
)

SYNC_DIRECTIONS = ("off", "pull", "push", "both")

# Required keys inside each normalized row returned by a hook.
HOOK_REQUIRED_KEYS = {
    "list_library": ("id", "title"),
    "pull_progress": ("id", "progress"),
    "now_playing": ("title",),
    "search": ("id", "title"),
}


def supported_hooks(manifest):
    """Return the subset of MEDIA_SERVER_HOOKS declared by a plugin manifest."""
    raw = getattr(manifest, "capabilities", None)
    if not raw:
        raw = getattr(manifest, "raw", {}).get("capabilities", ())
    if isinstance(raw, dict):
        raw = [k for k, v in raw.items() if v]
    return tuple(h for h in MEDIA_SERVER_HOOKS if h in (raw or ()))


def validate_result(hook, result):
    """Validate and return normalized output for a media-service hook."""
    if hook not in MEDIA_SERVER_HOOKS:
        msg = f"Unknown media-service hook: {hook}"
        raise host.PluginError(msg)
    if hook in HOOK_REQUIRED_KEYS:
        if not isinstance(result, list):
            msg = f"{hook} must return a list"
            raise host.PluginError(msg)
        needed = HOOK_REQUIRED_KEYS[hook]
        for row in result:
            if not isinstance(row, dict) or any(k not in row for k in needed):
                msg = f"{hook} rows must include {', '.join(needed)}"
                raise host.PluginError(msg)
    return result


def call_hook(user, manifest, hook, params=None, credentials=None):
    """Execute one media-service hook inside the sandbox and validate output."""
    if hook not in MEDIA_SERVER_HOOKS:
        msg = f"Unknown media-service hook: {hook}"
        raise host.PluginError(msg)
    declared = supported_hooks(manifest)
    if declared and hook not in declared:
        msg = f"Plugin {manifest.id} does not declare capability {hook}"
        raise host.PluginError(msg)
    result = host.run(user, manifest, hook, params=params, credentials=credentials)
    return validate_result(hook, result)
