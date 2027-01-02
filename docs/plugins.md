# Writing a Media Service Plugin

MediaLedger plugins run inside the isolated `plugins.host` sandbox with Ed25519 signing, resource limits, explicit user permission grants (`PluginGrant`), and audit logging (`PluginAudit`).

Built-in servers (Jellyfin, Navidrome, Komga, Suwayomi) and third-party plugins follow the same **Media Service Plugin Contract** (`src/plugins/adapter.py`).

## Declared Capabilities

Add any subset of the supported hooks to your plugin's `manifest.json`:

```json
{
  "id": "my-media-server",
  "name": "My Media Server",
  "version": "1.0.0",
  "capabilities": [
    "list_library",
    "pull_progress",
    "push_progress",
    "now_playing",
    "fetch_art",
    "search"
  ]
}
```

## Hook Shapes

| Hook | Direction | Normalized return value |
|---|---|---|
| `list_library` | pull | List of dicts containing at least `{"id": str, "title": str}` (optional: `kind`, `year`, `image`, `external_ids`). |
| `pull_progress` | pull | List of dicts containing at least `{"id": str, "progress": number}` (optional: `status`, `updated_at`, `part`). |
| `push_progress` | push | Dict acknowledging applied updates. |
| `now_playing` | pull | List of dicts containing at least `{"title": str}` (optional: `artist`, `release`, `playing`, `elapsed`, `duration`). |
| `fetch_art` | pull | Base64 bytes or image metadata for a remote item id. |
| `search` | pull | List of dicts containing at least `{"id": str, "title": str}`. |

## Credentials & Security

- Never bundle API keys or passwords inside a plugin zip.
- Pass credentials through encrypted `provider_keys` / user-granted scopes at runtime.
- Calling an undeclared hook or returning malformed rows raises `PluginError` before touching user data.

## Sync Directions

Each connected plugin supports the standard directions: `off`, `pull`, `push`, or `both`.
