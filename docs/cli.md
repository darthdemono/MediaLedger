# Command line

Whatever a page or button does, the shell can do too. Every command takes
`--user` and prints JSON: `{"ok": true, "command": "...", "data": ...}`.

With Docker, start each command with
`docker exec -w /medialedger medialedger python manage.py`.

## Bulk edits with a preview

```sh
ml ls --user you --select 'kind=game status=Planning'
ml edit --user you --select 'title~bloodborne' --set status=Backlog   # makes a plan
ml apply --user you 12        # one transaction; --yes above 100 rows
ml undo --user you 12
```

## Any page, any button

```sh
ml routes                     # every page and action with its path
ml routes share               # only the ones matching a word
ml web --user you home
ml web --user you nav_settings --data preset=screen      # press a button
ml web --user you /ml/music/ --out music.html
```

`ml web` sends the request through the whole app as that user, so the checks are
the same as in the browser. `--data key=value` posts a form field (repeat it for
lists), `--file key=PATH` uploads, `--post` posts an empty form, and `--out`
saves pictures and downloads. It refuses to run with `ML_TOKEN` set, because a
page can reach more than a scoped API key may.

## Share cards and story videos

```sh
ml card  --user you --track "Song title" --commentary --out card.png
ml story --user you --track 4007 --from 1:02 --seconds 60 \
  --sound none --commentary --detail composer --detail file --out story.mp4
```

## Wrapped pictures

```sh
ml wrapped --user you --data period=7d --out week.png
ml wrapped --user you --data period=year --data layout=collage --data theme=synthwave --out year.png
ml wrapped --user you --data period=custom --data from=2026-01-01 --data to=2026-03-31 --out q1.zip
```

See [Wrapped](wrapped.md) for every option.

## Reading your history from another tool

Tools such as Dossify need not open the database file. With an API key,
`/api/v1/diary`, `/api/v1/journal`, `/api/v1/listens` and
`/api/v1/exports/<name>` return the same records over HTTP, so they work with
PostgreSQL and from another machine.

## Audit

`ml audit --user you` lists the last 50 command line and MCP calls.
`ml describe` prints the whole contract, with exit codes.
