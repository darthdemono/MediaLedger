# Koito-compatible API keys

MediaLedger accepts ListenBrainz-style submissions from scrobblers. Keys are now scoped and stored hashed.

## Keys

Create a key on **Settings > API keys** (the secret is shown once), or from the shell:

```
python src/manage.py apikey create --user NAME --name laptop --scope listens:submit,listens:read --expires 90d --json
python src/manage.py apikey list --json
python src/manage.py apikey revoke KEY_ID --json
python src/manage.py apikey rotate KEY_ID --json
```

A key looks like `mlk_<8 hex>_<32 url-safe chars>`. Only a sha256 of the secret is stored.

## Scopes

`listens:submit`, `listens:read`, `library:read`, `library:write`, `profile:read`, `keys:manage`. A new key gets `listens:submit` and `listens:read`. Legacy user tokens keep working with every scope except `keys:manage`.

A missing scope returns 403 with `{"error": "missing scope", "scope": "..."}`.

## Headers

`Authorization: Token <key>`, `Authorization: Bearer <key>` or `X-API-Key: <key>`.

## Endpoints

| Method | Path | Scope |
|---|---|---|
| GET | `/apis/web/v1/user` | `profile:read` (who the key belongs to, its scopes and expiry) |
| GET | `/apis/web/v1/user/apikeys` | `keys:manage` (no secrets) |
| POST | `/apis/web/v1/user/apikeys` | `keys:manage` (201, secret returned once) |
| DELETE | `/apis/web/v1/user/apikeys/{id}` | `keys:manage` (204, revokes) |

A logged-in session passes any scope; its unsafe requests need the usual CSRF token.

## Check a key with unv

```
unv exec --entry MEDIALEDGER_API_KEY -- curl -H "Authorization: Token $MEDIALEDGER_API_KEY" https://HOST/apis/web/v1/user
```

## Web read API (`/apis/web/v1/`)

Read endpoints for Koito-style clients. Every one answers 401 without credentials and 403 with a key that lacks its scope. A session login works too. Every list is paged (`page` from 1, `limit` default 20, clamped to 100) and computed in the database, so no request loads a whole table. Other users' data never appears.

| Method | Path | Scope | Query |
|---|---|---|---|
| POST | `/apis/web/v1/login` | none | JSON `{"username","password"}` or a form post. 200 `{"user":{"username"}}` sets the session cookie; 401 otherwise |
| POST | `/apis/web/v1/logout` | none | 204, ends the session |
| GET | `/apis/web/v1/config` | none | `{"default_theme":"dark"}` |
| GET | `/apis/web/v1/health` | none | `{"status":"ok"}` |
| GET | `/apis/web/v1/listens` | `listens:read` | `page`, `limit`, `from`, `to` (unix seconds) |
| GET | `/apis/web/v1/now-playing` | `listens:read` | none |
| GET | `/apis/web/v1/export` | `listens:read` | none; every listen in Koito's export format, version 1 |
| GET | `/apis/web/v1/top/tracks` | `listens:read` | `period`, `page`, `limit` |
| GET | `/apis/web/v1/top/albums` | `listens:read` | `period`, `page`, `limit` |
| GET | `/apis/web/v1/top/artists` | `listens:read` | `period`, `page`, `limit` |
| GET | `/apis/web/v1/stats` | `listens:read` | `period` |
| GET | `/apis/web/v1/summary` | `listens:read` | `period` |
| GET | `/apis/web/v1/first-activity` | `listens:read` | none |
| GET | `/apis/web/v1/listen-activity` | `listens:read` | `range` (days, default 365, max 3650), `step` (day, week, month, year) |
| GET | `/apis/web/v1/search` | `library:read` | `q` (required, else 400); 10 results per kind |

`period` is `day`, `week`, `month`, `year` or `all_time` (the default). Any other value is a 400.

### Shapes and differences from Koito

The reference copy of Koito's handlers does not include its database layer or its paginated envelope, so the shapes below are MediaLedger's, built from the Koito field names where a field exists on both sides. Fields MediaLedger does not store are left out, not faked.

- **Paged lists** (`listens`, `top/*`) return `items`, `page`, `limit` and, for listens, `total` (the listen count). Koito's envelope names are not reproduced.
- **Track objects** have `id` (the catalogue track id, `null` when unknown), `title`, `artists` as `[{"name"}]` (one name, not split), `album` as a name (not an id), `musicbrainz_id` and `duration` in seconds. Omitted: `image`, `album_id`, `aliases`, `is_primary`, `time_listened`, `first_listen`, `all_time_rank`.
- **Top items** carry `listen_count` and the fields above. Artists are `{"name","listen_count"}`, albums `{"title","artists","listen_count"}`. No ids or images.
- **now-playing** is `{"currently_playing", "started_at", "track"}` as in Koito, with no `musicbrainz_id`, since the playing row does not store one.
- **stats** returns `listen_count`, `track_count`, `album_count`, `artist_count`, `minutes_listened` (from played time, else track length), `days_active`, `longest_streak`, `avg_daily_plays`, `tracks_per_artist`, `albums_per_artist`. The longest streak reads every active day in the period, which is bounded by the listening history, not by page size.
- **summary** is a MediaLedger summary: the counts above plus the top five artists, tracks and albums. Koito's summary generator (images, charts) is not in the reference, so it is not reproduced.
- **first-activity** gives `{"time": ISO or null}`. Koito returns the Unix epoch when there are no listens; MediaLedger returns `null`.
- **listen-activity** gives `{"activity": [{"start","listen_count"}], "streak"}`. Koito's bucket struct is not in the reference, so its fields are MediaLedger's. There are no artist, album, track, month, year or timezone filters; the server timezone is used.
- **search** has no `id:` lookup. Results are `artists`, `albums` and `tracks`, each with the MediaLedger id. The limit is fixed at 10 per kind.
- **config** always returns `dark`. **health** returns `ok`, not Koito's `ready`.
- **Login** is rate-limited by nothing yet. POST login and logout keep the normal CSRF check, so a non-browser client must use an API key instead of a session.
