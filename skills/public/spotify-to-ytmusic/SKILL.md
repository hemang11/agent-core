---
name: spotify-to-ytmusic
description: Migrate Spotify playlists or liked songs into YouTube Music. Use when the user wants to copy one playlist, all playlists, or liked songs from Spotify to YT Music, especially when they have a Spotify playlist URL, a Spotify bearer token, a Spotify client ID for PKCE, or a local liked-song JSON export that needs to be flattened and imported.
---

# Spotify To YouTube Music

Use the bundled scripts instead of rebuilding this workflow from scratch.

## Quick Start

- Run the main migrator with `python3 <path-to-skill>/scripts/spotify_to_ytmusic.py --help`.
- Use `--spotify-playlist <url-or-id>` for one playlist.
- Use `--all-playlists` for an account-wide playlist export.
- Use `--liked-songs` to apply YouTube Music likes instead of creating a playlist.
- Use `--spotify-liked-json <path>` when liked songs come from a local JSON dump instead of the Spotify API.
- Always pass `--dry-run` first unless the user explicitly wants the live migration immediately.

## Choose The Spotify Source

Use the simplest source that is already available:

1. If the user has a fresh Spotify bearer token, pass `--spotify-access-token` or set `SPOTIFY_ACCESS_TOKEN`.
2. If the user has a Spotify app client ID, use PKCE with `--spotify-client-id` or `SPOTIFY_CLIENT_ID`. Do not ask for a client secret; this workflow does not require one.
3. If liked songs are only available as a local GraphQL-style JSON export, flatten them first with `spotify_extract_liked_json.py`, then feed the output into `--spotify-liked-json`.

## Prepare YouTube Music Auth

The migrator expects a `ytmusicapi` auth file such as `browser.json` or `oauth.json`.

- If the user already has a YT Music auth file, pass `--yt-auth /path/to/browser.json`.
- If the user can copy authenticated request headers from `music.youtube.com`, create browser auth with:

```bash
pbpaste | python3 <path-to-skill>/scripts/spotify_to_ytmusic.py --setup-yt-browser
```

If `ytmusicapi` is missing, install it in a virtual environment rather than system-wide.

## Handle Liked Songs JSON Exports

When the user provides a large `liked.json` or another nested export with the shape
`data.me.library.tracks.items[*].track.data`, do not load the full file into context.
Flatten it with the bundled extractor:

```bash
python3 <path-to-skill>/scripts/spotify_extract_liked_json.py \
  /path/to/liked.json \
  --output /path/to/liked_flat.json
```

The extractor keeps only the import-relevant fields and reports whether the source file
looks partial.

If the user cannot access liked songs through the Spotify API, use the browser helper
at `scripts/spotify_export_liked_songs_browser.js` in the Spotify Web Player console,
save the resulting JSON, then flatten it if needed.

## Common Runs

Single playlist:

```bash
SPOTIFY_ACCESS_TOKEN='...' \
python3 <path-to-skill>/scripts/spotify_to_ytmusic.py \
  --spotify-playlist "<spotify-playlist-url>" \
  --yt-auth /path/to/browser.json \
  --dry-run
```

All playlists:

```bash
SPOTIFY_ACCESS_TOKEN='...' \
python3 <path-to-skill>/scripts/spotify_to_ytmusic.py \
  --all-playlists \
  --yt-auth /path/to/browser.json \
  --report-file /tmp/spotify_export_report.json
```

Liked songs from flattened JSON:

```bash
python3 <path-to-skill>/scripts/spotify_to_ytmusic.py \
  --liked-songs \
  --spotify-liked-json /path/to/liked_flat.json \
  --yt-auth /path/to/browser.json \
  --report-file /tmp/spotify_liked_report.json
```

## Review And Rerun

- Read the JSON report after each live run.
- Expect some noisy YT Music matches such as remix, acoustic, live, cover, or sped-up variants.
- If the user cares about accuracy, review the unmatched and weak matches and rerun only the affected playlist or liked-song subset.
- When matched songs collapse to the same YouTube `video_id`, the like step deduplicates them before applying likes.
