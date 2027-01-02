# Wrapped

A recap of any period as 9:16 pictures. Open **Wrapped** in the menu, or use `ml wrapped`.
Every option is part of the page address, so a bookmark is a saved preset.

## Periods

`period=7d`, `week`, `30d`, `month`, `last_month`, `year`, `last_year`, `all`,
`custom` with `from` and `to`, or `year=2025`.

## What to show

`sections=` takes any mix, drawn in that order: top_artists, top_albums, top_songs,
top_genres, totals, clock, weekday, months, streak, peak_day, repeat, late_night,
first_last, discoveries, decades, oldest, personality, iceberg, obscurity, movie, show,
game, book, comic, album, podcast, video, course, other, ratings, best_rated,
franchises, abandoned.

`n` (items per list, up to 100), `metric=plays|minutes`, `hide=name,name`,
`night_from`, `night_to`.

## Look

- `layout=poster|collage|receipt|festival|iceberg|spotlight`
- 26 themes (`theme=`), plus custom hex overrides (with colour pickers): `bg_top=`, `bg_bottom=`, `panel=`, `text=`, `muted=`, `accent=`
- `bg=cover` for a blurred cover, `font=`, `title=`, `subtitle=`, `footer=`, `scale=` (80 to 130%)
- Toggles: `pictures=1|0` (disable all pictures everywhere), `thumbs`, `show_name`, `show_period`, `show_ranks`, `show_moves`
- Card styling: `pad` (all sides, 0 to 400), `pad_top`, `pad_bottom`, `pad_left`, `pad_right` (defaults to Instagram Stories safe margins: top 250, bottom 250, left/right 64), `radius` (0 to 48), `tile_radius` (0 to 48), `panel_opacity` (0 to 100), `border` (0 to 8 px)
- Section order, width, and per-list item counts: `sections=` sets order; `spans=key:half|full,...` overrides width; `limits=key:count,...` overrides item count per list (blank uses `n`)
- Collage: `cols`, `rows` (up to 10), `kind`, `names`, `counts`, `tile_labels=overlay|below|none`,
  `order=rank|colour|brightness`, `fill=row|column|diagonal`, `gap`
- Your own top picture can be replaced, disabled, or reset directly on `/wrapped/` (or `hero=PATH` on the command line).

## Downloads

`fmt=png`, `zip` (one slide per section), `mp4` (needs ffmpeg, `seconds` per slide),
`json`, `csv`. The page also plays the slides as a story and can save the top songs as a
Navidrome playlist (`ml wrapped --data playlist=1`).

## Artwork

Local files and Navidrome first, then the stored cover address, then the Cover Art
Archive through MusicBrainz (one request a second, each album asked once). Anything
still missing gets a letter tile. Iceberg and obscurity use ListenBrainz listener counts
(no key needed).

## Change pictures

The picture list follows your layout, including extra rows in a collage. Use **Next pictures** to reach the rest of a long list.
Wrapped reuses your rankings for three minutes while drawing the pages. Artwork changes take effect on the next render.

**Change pictures** (under the preview) lists every picture your settings use. Replace one with your own, turn it off (a letter tile is drawn, or nothing at the top), set it back to automatic, or make it the big picture at the top. Choices are saved per user next to the database and apply to the picture, story, video and zip.

Command line: `ml wrapped --user U --data pictures=1` lists the keys; `--data picture=KEY` with `file=PATH`, `hide=1`, `reset=1` or `lead=1` changes one.
