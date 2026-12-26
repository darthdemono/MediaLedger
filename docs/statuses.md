# Statuses

| Status | Means | Changes by itself |
|---|---|---|
| Planning | Not started | A film or game you were waiting for moves here once it is out |
| In progress | You are on it | To Waiting when you catch up and more is announced; to Completed at the end |
| Rewatching | Going over it again (Rereading for books and comics, Replaying for games) | To In progress past where you stopped before; to Completed at the end |
| Waiting | Caught up, the rest is not out yet | To In progress when something new airs |
| Completed | Finished | No |
| Paused | Set aside, you mean to return | To In progress when you watch an episode |
| Dropped | Set aside for good | To In progress when you watch an episode |

Picking Rewatching on a finished film, anime, book or game opens a second entry, so the
first keeps its dates and score. A TV show or season stays one entry and counts the repeat
per episode. Playing something you already finished starts Rewatching without being asked.

In the API, Rewatching is status `14`.

Games can also be Endless (no end to reach), Backlog, Wishlist or Owned (not planned).

Waiting works in both directions. Catching up parks an entry only at the moment your
progress reaches the newest release, so a status you pick by hand is kept. A new release
wakes it within ten minutes of the calendar knowing about it, and you get a message. An
entry you set to Waiting while still behind stays there until something airs after that day.

The Waiting shelf on Home is ordered by what is due soonest. A title with no date says so.
