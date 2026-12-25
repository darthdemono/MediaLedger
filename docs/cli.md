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

## Audit

`ml audit --user you` lists the last 50 command line and MCP calls.
`ml describe` prints the whole contract, with exit codes.
