# REST API roadmap

Every user-facing feature and its place in the REST API. Paths are under `/api/v1`.
Webhooks, the ListenBrainz endpoints (`/1/`) and the Koito web API (`/apis/web/v1/`)
are separate, compatibility APIs.

## In the API

| Feature | App | Endpoints |
| --- | --- | --- |
| Media: list, detail, create, edit, delete (all types, seasons, episodes) | app | GET/POST/PATCH/DELETE /media/… |
| Watch history, change history, sync, recommendations, list membership | app | /media/…/history, changes_history, sync, lists |
| Provider search | app | GET /search/{media_type}/ |
| Statistics | app | GET /statistics/ |
| Calendar and reload | events | GET /calendar/, POST /calendar/update/ |
| Custom lists and items | lists | GET/POST/PATCH/DELETE /lists/… |
| Listens, music stats, top artists/albums/tracks (new) | listens | GET /listens/, /music/stats/, /music/top/{kind}/ |
| Entitlements, possessions, availability (new) | ownership | GET /library/{entitlements,possessions,availability}/ |
| Works: search, detail, log, rating, diary (new) | catalog, ledger | GET /works/, /works/{id}/, POST /works/{id}/log/, PUT /works/{id}/rating/, GET /diary/ |
| Wants, copies, rip queue, catch-up, videos (new) | social, ownership, ledger | /wants/, /library/possessions/, /rip-queue/, /catch-up/, /videos/ |
| Sports events, exports, plugins (new) | sports, integrations, plugins | /sports/events/, /exports/{name}/, /plugins/ |
| Work relations, franchises (new) | relations | GET /works/{id}/relations/, /franchises/, /franchises/{id}/ |

## Missing, most valuable first

| # | Feature | App | Planned method and path |
| --- | --- | --- | --- |
| 1 | Add, edit, dispose an entitlement; hide from public pages | ownership, ledger | POST/PATCH/DELETE /library/entitlements/… |
| 2 | Add, edit, delete a listen (Koito API has add and delete) | listens | POST/PATCH/DELETE /listens/… |
| 3 | Artist, album and song detail, merge, aliases (partly in /apis/web/v1) | listens | GET /music/{artists,albums,tracks}/{id}/ |
| 4 | Now playing: music and games | listens | GET /now-playing/ |
| 5 | Takes, notes, lyrics, commentary | listens | /music/takes/, /music/notes/, /music/tracks/{id}/lyrics/ |
| 6 | Music journal, rewind, connections | listens | GET /music/journal/{day}/, /music/rewind/{year}/ |
| 7 | Game runs, modes, ranks, art, trackers and game records | gameplay, app | /works/{id}/runs/, /games/{item_id}/records/ |
| 8 | Relation review and edits, franchise nesting | relations | POST /relations/, PATCH /relations/{id}/, PATCH /franchises/{id}/ |
| 9 | Sports attendance and follows | sports | /sports/events/{id}/attendance/, /sports/follows/ |
| 10 | Friends, plans, comments, social feed | social | /friends/, /plans/, /works/{id}/comments/ |
| 11 | Duplicates and browse | catalog | GET /duplicates/ |
| 12 | Tracker journal and feed | app | GET /journal/ |
| 13 | Public profile pages | app | GET /users/{username}/… |
| 14 | Imports, vault and markdown exports, backup | integrations, ledger | POST /imports/{source}/ |
| 15 | User preferences, notifications, avatar | users | GET/PATCH /me/… |
| 16 | API key management (exists outside /api/v1) | apikeys | keep where it is |

## Scopes

| Data | Read | Write |
| --- | --- | --- |
| Media, lists, library, relations, calendar, statistics, search | `library:read` | `library:write` |
| Listens and music | `listens:read` | `listens:submit` (no write route yet) |

`health` and `info` are public. Legacy user tokens hold every scope but `keys:manage`.

## Adding an endpoint

1. Subclass `LibraryView` or `ListensView` (`api/scopes.py`). The scope check comes with it.
2. For a paginated list use `page_schema` and `page_response` (`api/views/pages.py`),
   with a serializer in `api/serializers_read.py`. Always filter by `request.user`.
3. Add the route to `api/urls.py`, with a trailing `/?$`.
4. Run `python src/manage.py generate_openapi`.
5. `api/tests/test_routes.py` fails if a route is not in `openapi.yaml` or has no scope.
