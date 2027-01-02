# Connect Jellyfin, Navidrome and your phone

## Jellyfin, Plex, Emby and Kodi

**Settings, Integrations** shows one webhook address for each server. It contains a token that opens only the webhooks.

- Jellyfin: add the Webhook plugin, add a Generic destination with that address, and tick Play, Stop and user data events.
- Plex and Emby: paste the address into their webhook settings.
- Kodi: use a webhook add-on that sends the same JSON as Jellyfin.

**Settings, Integrations, Sync** can also push watched state back to Jellyfin and turn a franchise into a Jellyfin collection. Everything there is off until you choose it.

### Who writes what

MediaLedger is the record. The media server tells it what you played.

| When | Direction | What moves | What never happens |
|---|---|---|---|
| You press play or stop (webhook) | server to MediaLedger | the episode or film in progress, or finished | it never lowers progress |
| Every 10 minutes (Jellyfin) | server to MediaLedger | finished plays of the last two days | more than five flagged within one minute are a bulk mark, so they are left out |
| Import, Jellyfin, started by you | server to MediaLedger | everything flagged played, bulk marks included | a title you track as finished gets no second copy |
| Every 6 hours | server to MediaLedger | what the server holds | holding a title never marks it watched |
| You finish a film or TV episode, with push on | MediaLedger to Jellyfin | the played flag | nothing is ever unmarked |

Rules that always hold:

- What you do by hand wins. A title you delete stays deleted until you play it again.
- Push is off until you turn it on.
- Anime entries are not pushed to Jellyfin yet. Plex and Emby send webhooks and are never written to.
- The Jellyfin "mark played" and "mark unplayed" webhook events are ignored unless you enable them.

## Navidrome

1. Create an API key in **Settings, API keys** with the `listens:submit` scope (on by default).
2. Give Navidrome `ND_LISTENBRAINZ_BASEURL=http://medialedger:8000/1/`.
3. Paste the key in Navidrome's ListenBrainz settings.

Set `NAVIDROME_URL`, `NAVIDROME_USER` and `NAVIDROME_PASSWORD` to mirror your albums, loved songs and playlists.

## Phone scrobbling

Any app that can send to ListenBrainz with a custom server works: set the server to `https://your-address/1/` and the token to your API key. Apps that only speak Last.fm with a custom endpoint can use `https://your-address/2.0/`; **Music, Connections** shows what to enter.

## Sonarr, Radarr and Seerr

See [Environment variables](env-variables.md#sonarr-radarr-and-seerr-optional).
