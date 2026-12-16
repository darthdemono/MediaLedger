# Games playing now

MediaLedger shows the game you are playing on the Now playing page. It has an open endpoint, so any tool can report a game: a launcher plugin, a script, a Discord presence bridge, a process watcher. Nothing here is tied to one source.

## Endpoint

`POST /ml/games/playing`

Send the same token header the ListenBrainz endpoint uses (your token is on your profile settings page):

```
Authorization: Token <your token>
Content-Type: application/json
```

| Field | Meaning |
| --- | --- |
| `title` | Game name. Required unless `stopped` is true. |
| `source` | Your tool's name. Each source has its own entry, so two tools do not overwrite each other. |
| `details`, `state` | Optional text shown under the title. |
| `image` | Optional cover URL. |
| `started_at` | Optional start time, epoch seconds. |
| `stopped` | `true` clears the game for that `source`. |

Send the request again every 30 seconds while the game runs. A game that stops reporting disappears after 90 seconds.

```
curl -X POST http://localhost:8000/ml/games/playing \
  -H "Authorization: Token $TOKEN" -H "Content-Type: application/json" \
  -d '{"title": "Tetris", "source": "my script"}'
```

## Included helper

`tools/ml-game-watcher.py` uses only the Python standard library and has two modes:

- Discord Rich Presence: it listens on a `discord-ipc-N` socket and forwards what games announce.
- Process watching: `--proc 'regex=Game name'` reports a game while a process whose command line matches the regex is running. Add `--no-ipc` to skip the Discord socket. `--detail 'regex=Text'` shows Text under the game while a process matching the regex runs.

```
ML_URL=http://localhost:8000 ML_TOKEN=... python3 tools/ml-game-watcher.py --no-ipc --proc 'eldenring=Elden Ring'
```

## Recognising games automatically

`GET /ml/games/titles` (same token) returns `{"titles": [...]}`, the games you track. `tools/ml-game-watcher.py --auto` fetches that list every five minutes and reports any tracked game whose program is running, using the real process start time, and clears it when the program ends. No per-game rule is needed: add a game to your library and it is recognised. `--detail 'regex=Text'` still adds a detail line while a matching process runs.
