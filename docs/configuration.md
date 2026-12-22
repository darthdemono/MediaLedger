# Provider keys

MediaLedger talks to outside providers with API keys. There are two ways to set them.

## Environment

Set the variable itself, or the same name with `_FILE` for a secret file.

```yaml
environment:
  - TMDB_API=your-key
  - STEAM_API_KEY_FILE=/run/secrets/steam_api_key
```

A `_FILE` value is an absolute path, or a file name under `/run/secrets/`. Surrounding
whitespace is removed. The file is read at start, so restart after changing it.

## Admin panel

An admin (superuser) can open **Settings, Integrations, Provider API keys** and save a key.

- Saved keys are encrypted in the database with a key derived from `SECRET`. Set your own
  `SECRET`; if you change it, save the panel keys again.
- A saved key is never sent back to the browser. The page shows only whether it is set and
  where it comes from.
- The environment wins. A key set there cannot be changed in the panel.
- Changes apply at once to pages and background jobs, with no restart. A sync that needs the
  new key is scheduled within a minute.

## Keys

| Variable | Provider |
| -------- | -------- |
| `TMDB_API` | The Movie Database |
| `TVDB_API` | TVDB |
| `MAL_API` | MyAnimeList |
| `IGDB_ID`, `IGDB_SECRET` | IGDB |
| `BGG_API_TOKEN` | BoardGameGeek |
| `HARDCOVER_API` | Hardcover (the panel adds the `Bearer ` prefix for you) |
| `COMICVINE_API` | ComicVine |
| `STEAM_API_KEY` | Steam |
| `STEAMGRIDDB_API_KEY` | SteamGridDB |
| `TRAKT_API`, `TRAKT_API_SECRET` | Trakt |
| `ANILIST_ID`, `ANILIST_SECRET` | AniList |
| `SIMKL_ID`, `SIMKL_SECRET` | Simkl |
| `LASTFM_API_KEY` | Last.fm |
| `LISTENBRAINZ_TOKEN` | ListenBrainz |
| `NAVIDROME_API_KEY`, `NAVIDROME_PASSWORD` | Navidrome |
| `JELLYFIN_API_KEY`, `JELLYFIN_NOW_KEY` | Jellyfin |

Server addresses and user names are set in the environment only. See
[Environment Variables](env-variables.md).
