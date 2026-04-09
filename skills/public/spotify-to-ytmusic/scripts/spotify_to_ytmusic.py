#!/usr/bin/env python3
"""Port a Spotify playlist into YouTube Music.

Setup:
1. Create a Spotify app and add this redirect URI in the app settings:
   http://127.0.0.1:8898/callback
2. Export your Spotify client id:
   export SPOTIFY_CLIENT_ID="your_spotify_client_id"
   Or export a fresh Spotify bearer token from the web player:
   export SPOTIFY_ACCESS_TOKEN="your_spotify_access_token"
3. Install the only required dependency:
   python3 -m pip install ytmusicapi
4. Create a YouTube Music auth file once:
   pbpaste | python3 spotify_to_ytmusic.py --setup-yt-browser

Example:
  SPOTIFY_CLIENT_ID=... python3 spotify_to_ytmusic.py \
    "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
"""

from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import html
import json
import os
import re
import secrets
import string
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_REDIRECT_URI = "http://127.0.0.1:8898/callback"
DEFAULT_AUTH_NAMES = ("browser.json", "oauth.json")
SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_BASE = "https://api.spotify.com/v1"
SPOTIFY_SCOPES = "playlist-read-private playlist-read-collaborative user-library-read"


@dataclass
class SpotifyTrack:
    index: int
    spotify_id: str | None
    title: str
    artists: list[str]
    album: str | None
    duration_seconds: int | None
    isrc: str | None
    explicit: bool | None


@dataclass
class MatchResult:
    accepted: bool
    score: float
    query: str | None
    video_id: str | None
    yt_title: str | None
    yt_artists: list[str]
    yt_album: str | None
    reason: str | None = None


@dataclass
class SpotifyPlaylist:
    playlist_id: str
    name: str
    description: str | None
    spotify_url: str | None
    owner_name: str | None
    total_tracks: int | None


class SpotifyAuthError(RuntimeError):
    """Raised when Spotify auth fails."""


class SpotifyApiError(RuntimeError):
    """Raised when a Spotify API call fails."""


class AuthCallbackServer(HTTPServer):
    """Tiny loopback server for Spotify PKCE auth."""

    def __init__(self, server_address: tuple[str, int], handler_cls: type[BaseHTTPRequestHandler]):
        super().__init__(server_address, handler_cls)
        self.auth_code: str | None = None
        self.auth_error: str | None = None
        self.expected_state: str | None = None
        self.expected_path: str = "/callback"
        self.done = threading.Event()


class AuthCallbackHandler(BaseHTTPRequestHandler):
    """Accept the loopback redirect and stash the auth code on the server."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != self.server.expected_path:
            self.send_error(404, "Unknown callback path")
            return

        params = urllib.parse.parse_qs(parsed.query)
        state = params.get("state", [""])[0]
        if state != self.server.expected_state:
            self.server.auth_error = "Spotify returned an invalid state value."
            self._write_page(
                400,
                "Spotify auth failed",
                "The returned state value did not match the request.",
            )
            self.server.done.set()
            return

        if "error" in params:
            self.server.auth_error = params["error"][0]
            self._write_page(
                400,
                "Spotify auth failed",
                f"Spotify returned: {self.server.auth_error}",
            )
            self.server.done.set()
            return

        code = params.get("code", [""])[0]
        if not code:
            self.server.auth_error = "Spotify did not return an authorization code."
            self._write_page(
                400,
                "Spotify auth failed",
                "No authorization code was returned.",
            )
            self.server.done.set()
            return

        self.server.auth_code = code
        self._write_page(
            200,
            "Spotify auth complete",
            "You can close this tab and return to the terminal.",
        )
        self.server.done.set()

    def _write_page(self, status: int, title: str, body: str) -> None:
        content = f"""<!doctype html>
<html>
<head><meta charset="utf-8"><title>{html.escape(title)}</title></head>
<body style="font-family: sans-serif; margin: 2rem;">
  <h1>{html.escape(title)}</h1>
  <p>{html.escape(body)}</p>
</body>
</html>
"""
        encoded = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Copy a Spotify playlist into YouTube Music.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  pbpaste | python3 spotify_to_ytmusic.py --setup-yt-browser\n"
            "  SPOTIFY_CLIENT_ID=... python3 spotify_to_ytmusic.py "
            "\"https://open.spotify.com/playlist/<playlist_id>\"\n"
            "  SPOTIFY_CLIENT_ID=... python3 spotify_to_ytmusic.py <playlist_id> --dry-run\n"
            "  SPOTIFY_CLIENT_ID=... python3 spotify_to_ytmusic.py --all-playlists --liked-songs\n"
            "  python3 spotify_to_ytmusic.py --liked-songs --spotify-liked-json liked.json\n"
        ),
    )
    parser.add_argument(
        "spotify_playlist",
        nargs="?",
        help="Spotify playlist URL, URI, or raw playlist id.",
    )
    parser.add_argument(
        "--spotify-client-id",
        default=os.environ.get("SPOTIFY_CLIENT_ID"),
        help="Spotify app client id. Defaults to SPOTIFY_CLIENT_ID.",
    )
    parser.add_argument(
        "--spotify-access-token",
        default=os.environ.get("SPOTIFY_ACCESS_TOKEN"),
        help="Spotify bearer token. If set, skips PKCE auth. Defaults to SPOTIFY_ACCESS_TOKEN.",
    )
    parser.add_argument(
        "--spotify-redirect-uri",
        default=DEFAULT_REDIRECT_URI,
        help=(
            "Loopback redirect URI configured in your Spotify app. "
            f"Default: {DEFAULT_REDIRECT_URI}"
        ),
    )
    parser.add_argument(
        "--yt-auth",
        help=(
            "Path to a YouTube Music auth file. Defaults to browser.json or oauth.json "
            "next to this script."
        ),
    )
    parser.add_argument(
        "--setup-yt-browser",
        action="store_true",
        help="Create a ytmusicapi browser auth file from request headers on stdin.",
    )
    parser.add_argument(
        "--all-playlists",
        action="store_true",
        help="Export all playlists from the authenticated Spotify account.",
    )
    parser.add_argument(
        "--liked-songs",
        action="store_true",
        help="Import Spotify Liked Songs into YouTube Music liked songs.",
    )
    parser.add_argument(
        "--spotify-liked-json",
        help=(
            "Path to a JSON export of Spotify liked songs from the browser exporter. "
            "If set, liked songs import skips Spotify API reads."
        ),
    )
    parser.add_argument(
        "--playlist-title",
        help="Override the destination YouTube Music playlist title.",
    )
    parser.add_argument(
        "--playlist-description",
        help="Override the destination YouTube Music playlist description.",
    )
    parser.add_argument(
        "--privacy-status",
        default="PRIVATE",
        choices=("PRIVATE", "PUBLIC", "UNLISTED"),
        help="Privacy for the new YouTube Music playlist.",
    )
    parser.add_argument(
        "--search-limit",
        type=int,
        default=5,
        help="Number of YouTube Music results to evaluate per search.",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=0.67,
        help="Minimum match score required to accept a YouTube Music result.",
    )
    parser.add_argument(
        "--playlist-limit",
        type=int,
        help="Only process the first N Spotify playlists. Useful with --all-playlists.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Only process the first N Spotify tracks per playlist. Useful for testing.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not create a YouTube Music playlist. Only print the match plan.",
    )
    parser.add_argument(
        "--no-open-browser",
        action="store_true",
        help="Print the Spotify auth URL instead of opening it automatically.",
    )
    parser.add_argument(
        "--report-file",
        help="Optional path for a JSON migration report.",
    )
    return parser


def import_ytmusic() -> tuple[Any, Any]:
    try:
        from ytmusicapi import YTMusic, setup  # type: ignore[import-not-found]
    except ImportError as exc:
        raise SystemExit(
            "ytmusicapi is required. Install it with: python3 -m pip install ytmusicapi"
        ) from exc
    return YTMusic, setup


def resolve_yt_auth_path(raw_path: str | None) -> Path:
    if raw_path:
        return Path(raw_path).expanduser().resolve()

    for candidate_name in DEFAULT_AUTH_NAMES:
        candidate = SCRIPT_DIR / candidate_name
        if candidate.exists():
            return candidate

    return (SCRIPT_DIR / DEFAULT_AUTH_NAMES[0]).resolve()


def read_stdin_headers() -> str:
    if sys.stdin.isatty():
        print("Paste the copied YT Music request headers, then press Ctrl-D:")
    raw = sys.stdin.read()
    if not raw.strip():
        raise SystemExit("No headers were provided on stdin.")
    return raw


def setup_yt_browser_auth(auth_path: Path) -> None:
    _, ytmusic_setup = import_ytmusic()
    auth_path.parent.mkdir(parents=True, exist_ok=True)
    headers_raw = read_stdin_headers()
    ytmusic_setup(filepath=str(auth_path), headers_raw=headers_raw)
    print(f"Saved YouTube Music auth file to {auth_path}")


def parse_spotify_playlist_id(value: str) -> str:
    value = value.strip()
    url_match = re.search(r"open\.spotify\.com/playlist/([A-Za-z0-9]+)", value)
    if url_match:
        return url_match.group(1)

    uri_match = re.fullmatch(r"spotify:playlist:([A-Za-z0-9]+)", value)
    if uri_match:
        return uri_match.group(1)

    if re.fullmatch(r"[A-Za-z0-9]+", value):
        return value

    raise SystemExit(
        "Could not parse the Spotify playlist id. Pass a playlist URL, URI, or raw id."
    )


def parse_redirect_uri(redirect_uri: str) -> tuple[str, int, str]:
    parsed = urllib.parse.urlparse(redirect_uri)
    if parsed.scheme != "http":
        raise SystemExit("Spotify redirect URI must use http:// for loopback auth.")
    if not parsed.hostname or not parsed.port:
        raise SystemExit("Spotify redirect URI must include a hostname and port.")
    path = parsed.path or "/callback"
    return parsed.hostname, parsed.port, path


def make_code_verifier(length: int = 64) -> str:
    alphabet = string.ascii_letters + string.digits + "-._~"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def make_code_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def start_auth_server(host: str, port: int, path: str, expected_state: str) -> AuthCallbackServer:
    server = AuthCallbackServer((host, port), AuthCallbackHandler)
    server.expected_state = expected_state
    server.expected_path = path
    server.timeout = 0.5

    thread = threading.Thread(target=_serve_until_done, args=(server,), daemon=True)
    thread.start()
    return server


def _serve_until_done(server: AuthCallbackServer) -> None:
    while not server.done.is_set():
        server.handle_request()


def authorize_spotify(
    client_id: str,
    redirect_uri: str,
    open_browser: bool,
    timeout_seconds: int = 180,
) -> str:
    host, port, path = parse_redirect_uri(redirect_uri)
    state = secrets.token_urlsafe(24)
    code_verifier = make_code_verifier()
    code_challenge = make_code_challenge(code_verifier)

    params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "code_challenge_method": "S256",
            "code_challenge": code_challenge,
            "scope": SPOTIFY_SCOPES,
            "state": state,
        }
    )
    auth_url = f"{SPOTIFY_AUTH_URL}?{params}"

    server = start_auth_server(host, port, path, state)
    try:
        print("Spotify authorization URL:")
        print(auth_url)
        if open_browser:
            webbrowser.open(auth_url)

        if not server.done.wait(timeout_seconds):
            raise SpotifyAuthError("Timed out waiting for Spotify authorization callback.")
        if server.auth_error:
            raise SpotifyAuthError(server.auth_error)
        if not server.auth_code:
            raise SpotifyAuthError("Spotify authorization did not return a code.")
    finally:
        server.done.set()
        server.server_close()

    token_data = spotify_token_request(
        {
            "client_id": client_id,
            "grant_type": "authorization_code",
            "code": server.auth_code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
        }
    )
    access_token = token_data.get("access_token")
    if not access_token:
        raise SpotifyAuthError("Spotify token response did not include an access token.")
    return access_token


def spotify_token_request(data: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(
        SPOTIFY_TOKEN_URL,
        data=urllib.parse.urlencode(data).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SpotifyAuthError(f"Spotify token request failed: {body}") from exc


def spotify_get(access_token: str, url_or_path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if url_or_path.startswith("http://") or url_or_path.startswith("https://"):
        url = url_or_path
        if params:
            separator = "&" if "?" in url else "?"
            url = f"{url}{separator}{urllib.parse.urlencode(params)}"
    else:
        query = urllib.parse.urlencode(params or {})
        url = f"{SPOTIFY_API_BASE}{url_or_path}"
        if query:
            url = f"{url}?{query}"

    while True:
        request = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                retry_after = int(exc.headers.get("Retry-After", "1"))
                time.sleep(max(retry_after, 1))
                continue
            body = exc.read().decode("utf-8", errors="replace")
            raise SpotifyApiError(f"Spotify API request failed: {body}") from exc


def clean_spotify_description(raw_description: str | None) -> str:
    if not raw_description:
        return ""
    plain = html.unescape(raw_description)
    plain = re.sub(r"<[^>]+>", " ", plain)
    return re.sub(r"\s+", " ", plain).strip()


def fetch_spotify_playlist(access_token: str, playlist_id: str, limit: int | None) -> tuple[dict[str, Any], list[SpotifyTrack]]:
    metadata = spotify_get(
        access_token,
        f"/playlists/{playlist_id}",
        params={
            "fields": "name,description,external_urls.spotify,owner(display_name),items(total)",
        },
    )

    tracks: list[SpotifyTrack] = []
    next_url: str | None = f"{SPOTIFY_API_BASE}/playlists/{playlist_id}/items"
    params: dict[str, Any] | None = {
        "limit": 50,
        "offset": 0,
        "additional_types": "track",
        "fields": (
            "items(is_local,item(id,name,artists(name),album(name),duration_ms,"
            "external_ids(isrc),explicit,type)),next,total"
        ),
    }

    while next_url:
        page = spotify_get(access_token, next_url, params=params)
        params = None

        for item in page.get("items", []):
            if limit is not None and len(tracks) >= limit:
                next_url = None
                break

            track = item.get("item") or item.get("track") or {}
            if item.get("is_local") or not track or track.get("type") != "track":
                continue

            artists = [artist.get("name", "").strip() for artist in track.get("artists", []) if artist.get("name")]
            title = (track.get("name") or "").strip()
            if not title or not artists:
                continue

            tracks.append(
                SpotifyTrack(
                    index=len(tracks) + 1,
                    spotify_id=track.get("id"),
                    title=title,
                    artists=artists,
                    album=(track.get("album") or {}).get("name"),
                    duration_seconds=_duration_ms_to_seconds(track.get("duration_ms")),
                    isrc=(track.get("external_ids") or {}).get("isrc"),
                    explicit=track.get("explicit"),
                )
            )

        next_url = page.get("next")

    return metadata, tracks


def fetch_spotify_playlists(access_token: str, playlist_limit: int | None) -> list[SpotifyPlaylist]:
    playlists: list[SpotifyPlaylist] = []
    next_url: str | None = f"{SPOTIFY_API_BASE}/me/playlists"
    params: dict[str, Any] | None = {
        "limit": 50,
        "offset": 0,
    }

    while next_url:
        page = spotify_get(access_token, next_url, params=params)
        params = None

        for item in page.get("items", []):
            if playlist_limit is not None and len(playlists) >= playlist_limit:
                next_url = None
                break

            playlist_id = item.get("id")
            if not playlist_id:
                continue

            playlists.append(
                SpotifyPlaylist(
                    playlist_id=str(playlist_id),
                    name=str(item.get("name") or playlist_id),
                    description=item.get("description"),
                    spotify_url=(item.get("external_urls") or {}).get("spotify"),
                    owner_name=(item.get("owner") or {}).get("display_name"),
                    total_tracks=((item.get("tracks") or item.get("items") or {}).get("total")),
                )
            )

        next_url = page.get("next")

    return playlists


def build_spotify_track(track: dict[str, Any], index: int) -> SpotifyTrack | None:
    if not track or track.get("type") != "track":
        return None

    artists = [artist.get("name", "").strip() for artist in track.get("artists", []) if artist.get("name")]
    title = (track.get("name") or "").strip()
    if not title or not artists:
        return None

    return SpotifyTrack(
        index=index,
        spotify_id=track.get("id"),
        title=title,
        artists=artists,
        album=(track.get("album") or {}).get("name"),
        duration_seconds=_duration_ms_to_seconds(track.get("duration_ms")),
        isrc=(track.get("external_ids") or {}).get("isrc"),
        explicit=track.get("explicit"),
    )


def fetch_spotify_liked_songs(access_token: str, limit: int | None) -> tuple[dict[str, Any], list[SpotifyTrack]]:
    metadata = {
        "name": "Liked Songs",
        "description": "Saved tracks from Spotify Your Music.",
        "external_urls": {"spotify": "https://open.spotify.com/collection/tracks"},
    }

    tracks: list[SpotifyTrack] = []
    next_url: str | None = f"{SPOTIFY_API_BASE}/me/tracks"
    params: dict[str, Any] | None = {
        "limit": 50,
        "offset": 0,
    }

    while next_url:
        page = spotify_get(access_token, next_url, params=params)
        params = None

        for item in page.get("items", []):
            if limit is not None and len(tracks) >= limit:
                next_url = None
                break

            built = build_spotify_track(item.get("track") or {}, len(tracks) + 1)
            if built is not None:
                tracks.append(built)

        next_url = page.get("next")

    return metadata, tracks


def load_spotify_tracks_from_json(json_path: str, default_name: str) -> tuple[dict[str, Any], list[SpotifyTrack]]:
    path = Path(json_path).expanduser().resolve()
    payload = json.loads(path.read_text(encoding="utf-8"))

    if isinstance(payload, dict):
        raw_tracks = payload.get("tracks")
        metadata = {
            "name": payload.get("name") or default_name,
            "description": payload.get("description") or f"Imported from local JSON: {path.name}",
            "external_urls": {"spotify": payload.get("spotify_url") or ""},
        }
    elif isinstance(payload, list):
        raw_tracks = payload
        metadata = {
            "name": default_name,
            "description": f"Imported from local JSON: {path.name}",
            "external_urls": {"spotify": ""},
        }
    else:
        raise SystemExit(f"Unsupported JSON format in {path}")

    if not isinstance(raw_tracks, list):
        raise SystemExit(f"No track list found in {path}")

    tracks: list[SpotifyTrack] = []
    for index, item in enumerate(raw_tracks, start=1):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or item.get("name") or "").strip()
        artists_value = item.get("artists") or []
        if isinstance(artists_value, str):
            artists = [part.strip() for part in artists_value.split(",") if part.strip()]
        elif isinstance(artists_value, list):
            artists = [str(part).strip() for part in artists_value if str(part).strip()]
        else:
            artists = []

        if not title or not artists:
            continue

        duration_seconds = item.get("duration_seconds")
        if not isinstance(duration_seconds, int):
            duration_seconds = None

        tracks.append(
            SpotifyTrack(
                index=index,
                spotify_id=item.get("spotify_id"),
                title=title,
                artists=artists,
                album=str(item.get("album")).strip() if item.get("album") else None,
                duration_seconds=duration_seconds,
                isrc=item.get("isrc"),
                explicit=item.get("explicit") if isinstance(item.get("explicit"), bool) else None,
            )
        )

    return metadata, tracks


def _duration_ms_to_seconds(duration_ms: Any) -> int | None:
    if isinstance(duration_ms, int):
        return max(duration_ms // 1000, 0)
    return None


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    value = unicodedata.normalize("NFKD", value)
    value = value.encode("ascii", "ignore").decode("ascii")
    value = value.lower()
    value = value.replace("&", " and ")
    value = re.sub(r"\b(feat|ft|featuring)\b\.?", " ", value)
    value = re.sub(r"[\(\[].*?[\)\]]", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def simplify_title(value: str | None) -> str:
    if not value:
        return ""
    simplified = value
    simplified = re.sub(
        r"\s*[-:]\s*(remaster(ed)?|version|edit|radio edit|mono|stereo|clean|explicit).*$",
        "",
        simplified,
        flags=re.IGNORECASE,
    )
    simplified = re.sub(
        r"[\(\[].*?(remaster(ed)?|version|edit|radio edit|mono|stereo|clean|explicit).*?[\)\]]",
        " ",
        simplified,
        flags=re.IGNORECASE,
    )
    return normalize_text(simplified)


def similarity(left: str | None, right: str | None) -> float:
    normalized_left = normalize_text(left)
    normalized_right = normalize_text(right)
    if not normalized_left or not normalized_right:
        return 0.0
    if normalized_left == normalized_right:
        return 1.0
    return difflib.SequenceMatcher(a=normalized_left, b=normalized_right).ratio()


def title_similarity(left: str | None, right: str | None) -> float:
    return max(
        similarity(left, right),
        difflib.SequenceMatcher(a=simplify_title(left), b=simplify_title(right)).ratio()
        if simplify_title(left) and simplify_title(right)
        else 0.0,
    )


def duration_from_yt_result(result: dict[str, Any]) -> int | None:
    duration_seconds = result.get("duration_seconds")
    if isinstance(duration_seconds, int):
        return duration_seconds

    duration = result.get("duration")
    if isinstance(duration, str):
        parts = duration.split(":")
        if all(part.isdigit() for part in parts):
            total = 0
            for part in parts:
                total = total * 60 + int(part)
            return total
    return None


def yt_album_name(result: dict[str, Any]) -> str | None:
    album = result.get("album")
    if isinstance(album, dict):
        return album.get("name")
    if isinstance(album, str):
        return album
    return None


def yt_artist_names(result: dict[str, Any]) -> list[str]:
    artists = result.get("artists")
    if not isinstance(artists, list):
        return []
    names = []
    for artist in artists:
        if isinstance(artist, dict) and artist.get("name"):
            names.append(str(artist["name"]).strip())
        elif isinstance(artist, str):
            names.append(artist.strip())
    return [name for name in names if name]


def artist_similarity(spotify_artists: list[str], yt_artists: list[str]) -> float:
    if not spotify_artists or not yt_artists:
        return 0.0

    best_primary = max(similarity(spotify_artists[0], yt_artist) for yt_artist in yt_artists)
    left_joined = " ".join(spotify_artists[:3])
    right_joined = " ".join(yt_artists[:3])
    return max(best_primary, similarity(left_joined, right_joined))


def duration_score(left_seconds: int | None, right_seconds: int | None) -> float:
    if left_seconds is None or right_seconds is None:
        return 0.5
    delta = abs(left_seconds - right_seconds)
    if delta <= 2:
        return 1.0
    if delta <= 5:
        return 0.9
    if delta <= 10:
        return 0.65
    if delta <= 20:
        return 0.35
    return 0.0


def candidate_score(track: SpotifyTrack, result: dict[str, Any]) -> float:
    yt_title = result.get("title")
    yt_artists = yt_artist_names(result)
    yt_album = yt_album_name(result)
    yt_duration = duration_from_yt_result(result)

    score = 0.0
    score += 0.55 * title_similarity(track.title, yt_title)
    score += 0.25 * artist_similarity(track.artists, yt_artists)
    score += 0.10 * (similarity(track.album, yt_album) if track.album and yt_album else 0.5)
    score += 0.10 * duration_score(track.duration_seconds, yt_duration)

    result_type = str(result.get("resultType", "")).lower()
    category = str(result.get("category", "")).lower()
    if "song" in result_type or "song" in category:
        score += 0.03
    if "video" in result_type:
        score -= 0.07

    return max(0.0, min(score, 1.0))


def dedupe_queries(values: list[tuple[str, str | None]]) -> list[tuple[str, str | None]]:
    seen: set[tuple[str, str | None]] = set()
    deduped: list[tuple[str, str | None]] = []
    for query, search_filter in values:
        normalized_query = normalize_text(query)
        if not normalized_query:
            continue
        key = (normalized_query, search_filter)
        if key in seen:
            continue
        seen.add(key)
        deduped.append((query, search_filter))
    return deduped


def build_search_queries(track: SpotifyTrack) -> list[tuple[str, str | None]]:
    primary_artist = track.artists[0]
    first_two_artists = " ".join(track.artists[:2])
    queries = [
        (f"{track.title} {first_two_artists}", "songs"),
        (f"{track.title} {primary_artist}", "songs"),
        (track.title, "songs"),
    ]
    if track.album:
        queries.append((f"{track.title} {primary_artist} {track.album}", "songs"))
    queries.append((f"{track.title} {primary_artist}", None))
    return dedupe_queries(queries)


def search_ytmusic(ytmusic: Any, query: str, search_filter: str | None, limit: int) -> list[dict[str, Any]]:
    kwargs: dict[str, Any] = {"limit": limit}
    if search_filter:
        kwargs["filter"] = search_filter

    try:
        results = ytmusic.search(query, **kwargs)
    except TypeError:
        kwargs.pop("limit", None)
        results = ytmusic.search(query, **kwargs)

    if not isinstance(results, list):
        return []
    return [result for result in results if isinstance(result, dict) and result.get("videoId")]


def best_match_for_track(
    ytmusic: Any,
    track: SpotifyTrack,
    search_limit: int,
    min_score: float,
) -> MatchResult:
    candidates: list[tuple[float, dict[str, Any], str]] = []
    seen_video_ids: set[str] = set()

    for query, search_filter in build_search_queries(track):
        results = search_ytmusic(ytmusic, query, search_filter, search_limit)
        for result in results:
            video_id = str(result.get("videoId"))
            if not video_id or video_id in seen_video_ids:
                continue
            seen_video_ids.add(video_id)
            score = candidate_score(track, result)
            candidates.append((score, result, query))

        if candidates and max(candidates, key=lambda item: item[0])[0] >= 0.93:
            break

    if not candidates:
        return MatchResult(
            accepted=False,
            score=0.0,
            query=None,
            video_id=None,
            yt_title=None,
            yt_artists=[],
            yt_album=None,
            reason="No YouTube Music search results.",
        )

    best_score, best_result, best_query = max(candidates, key=lambda item: item[0])
    yt_title = best_result.get("title")
    yt_artists = yt_artist_names(best_result)
    yt_album = yt_album_name(best_result)
    accepted = best_score >= min_score
    return MatchResult(
        accepted=accepted,
        score=best_score,
        query=best_query,
        video_id=str(best_result.get("videoId")),
        yt_title=str(yt_title) if yt_title else None,
        yt_artists=yt_artists,
        yt_album=yt_album,
        reason=None if accepted else "Best result scored below the acceptance threshold.",
    )


def create_ytmusic_client(auth_path: Path) -> Any:
    YTMusic, _ = import_ytmusic()
    if not auth_path.exists():
        raise SystemExit(
            f"YouTube Music auth file not found at {auth_path}.\n"
            "Create it once with:\n"
            f"  pbpaste | python3 {Path(__file__).name} --setup-yt-browser --yt-auth {auth_path}"
        )
    return YTMusic(str(auth_path))


def chunked(values: list[str], size: int) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def build_destination_description(
    metadata: dict[str, Any],
    override: str | None,
) -> str:
    if override is not None:
        return override
    source_name = metadata.get("name") or "Spotify playlist"
    source_description = clean_spotify_description(metadata.get("description"))
    base = f"Imported from Spotify: {source_name}"
    if source_description:
        return f"{base} | {source_description}"[:5000]
    return base


def build_report(
    playlist_id: str,
    metadata: dict[str, Any],
    yt_playlist_id: str | None,
    tracks: list[SpotifyTrack],
    matches: list[MatchResult],
) -> dict[str, Any]:
    matched = []
    unmatched = []
    for track, match in zip(tracks, matches, strict=True):
        row = {
            "spotify_track": asdict(track),
            "match": asdict(match),
        }
        if match.accepted:
            matched.append(row)
        else:
            unmatched.append(row)

    return {
        "spotify_playlist_id": playlist_id,
        "spotify_playlist_name": metadata.get("name"),
        "spotify_playlist_url": (metadata.get("external_urls") or {}).get("spotify"),
        "youtube_music_playlist_id": yt_playlist_id,
        "total_tracks": len(tracks),
        "matched_tracks": len(matched),
        "unmatched_tracks": len(unmatched),
        "matched": matched,
        "unmatched": unmatched,
    }


def maybe_write_report(report_file: str | None, report: dict[str, Any]) -> None:
    if not report_file:
        return
    output_path = Path(report_file).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote report to {output_path}")


def print_match_line(track: SpotifyTrack, match: MatchResult) -> None:
    artist_text = ", ".join(track.artists)
    if match.accepted:
        target_artists = ", ".join(match.yt_artists) or "unknown artist"
        print(
            f"[{track.index:03d}] match {match.score:.2f} | "
            f"{track.title} - {artist_text} -> {match.yt_title} - {target_artists}"
        )
        return

    print(
        f"[{track.index:03d}] skip  {match.score:.2f} | "
        f"{track.title} - {artist_text} | {match.reason}"
    )


def create_ytmusic_playlist(
    ytmusic: Any,
    title: str,
    description: str,
    privacy_status: str,
    video_ids: list[str],
) -> str:
    response = ytmusic.create_playlist(title, description, privacy_status=privacy_status)
    if isinstance(response, dict):
        raise RuntimeError(f"YouTube Music create_playlist failed: {response}")
    playlist_id = str(response)
    for chunk in chunked(video_ids, 50):
        add_response = ytmusic.add_playlist_items(playlist_id, chunk, duplicates=True)
        if isinstance(add_response, dict) and add_response.get("status") not in (None, "STATUS_SUCCEEDED"):
            raise RuntimeError(f"YouTube Music add_playlist_items failed: {add_response}")
    return playlist_id


def like_ytmusic_songs(ytmusic: Any, video_ids: list[str]) -> int:
    liked_count = 0
    seen_video_ids: set[str] = set()
    for video_id in video_ids:
        if video_id in seen_video_ids:
            continue
        seen_video_ids.add(video_id)
        ytmusic.rate_song(video_id, "LIKE")
        liked_count += 1
    return liked_count


def migrate_single_playlist(
    ytmusic: Any,
    access_token: str,
    playlist_id: str,
    args: argparse.Namespace,
    match_cache: dict[tuple[str, tuple[str, ...], str], MatchResult],
) -> dict[str, Any]:
    metadata, tracks = fetch_spotify_playlist(access_token, playlist_id, args.limit)
    playlist_name = str(metadata.get("name") or playlist_id)

    print(f"Loaded {len(tracks)} Spotify tracks from '{playlist_name}'.")

    if not tracks:
        report = build_report(playlist_id, metadata, None, [], [])
        report["status"] = "skipped_empty"
        report["message"] = "No Spotify tracks were found in the playlist."
        print("Skipping empty playlist.")
        return report

    matches: list[MatchResult] = []
    for track in tracks:
        cache_key = (
            simplify_title(track.title),
            tuple(normalize_text(artist) for artist in track.artists[:3]),
            normalize_text(track.album),
        )
        cached = match_cache.get(cache_key)
        if cached is None:
            cached = best_match_for_track(
                ytmusic=ytmusic,
                track=track,
                search_limit=args.search_limit,
                min_score=args.min_score,
            )
            match_cache[cache_key] = cached
        matches.append(cached)
        print_match_line(track, cached)

    matched_video_ids = [match.video_id for match in matches if match.accepted and match.video_id]
    if not matched_video_ids:
        report = build_report(playlist_id, metadata, None, tracks, matches)
        report["status"] = "skipped_no_matches"
        report["message"] = "No tracks met the match threshold."
        print("No tracks met the match threshold. Skipping playlist creation.")
        return report

    yt_playlist_id: str | None = None
    if args.dry_run:
        print("Dry run complete. No YouTube Music playlist was created.")
    else:
        playlist_title = args.playlist_title or playlist_name
        playlist_description = build_destination_description(metadata, args.playlist_description)
        yt_playlist_id = create_ytmusic_playlist(
            ytmusic=ytmusic,
            title=playlist_title,
            description=playlist_description,
            privacy_status=args.privacy_status,
            video_ids=matched_video_ids,
        )
        print(f"Created YouTube Music playlist: {yt_playlist_id}")

    report = build_report(playlist_id, metadata, yt_playlist_id, tracks, matches)
    report["status"] = "dry_run" if args.dry_run else "created"
    report["message"] = None

    unmatched_count = sum(1 for match in matches if not match.accepted)
    print(
        f"Summary: matched {len(matched_video_ids)}/{len(tracks)} tracks, "
        f"unmatched {unmatched_count}."
    )
    return report


def migrate_liked_songs(
    ytmusic: Any,
    access_token: str | None,
    args: argparse.Namespace,
    match_cache: dict[tuple[str, tuple[str, ...], str], MatchResult],
) -> dict[str, Any]:
    if args.spotify_liked_json:
        metadata, tracks = load_spotify_tracks_from_json(args.spotify_liked_json, "Liked Songs")
    else:
        if not access_token:
            raise SystemExit("Spotify access token or client id is required to read liked songs from Spotify.")
        metadata, tracks = fetch_spotify_liked_songs(access_token, args.limit)
    print(f"Loaded {len(tracks)} Spotify liked songs.")

    if not tracks:
        report = build_report("liked_songs", metadata, None, [], [])
        report["status"] = "skipped_empty"
        report["message"] = "No Spotify liked songs were found."
        report["destination"] = "ytmusic_liked_songs"
        print("Skipping empty liked songs.")
        return report

    matches: list[MatchResult] = []
    for track in tracks:
        cache_key = (
            simplify_title(track.title),
            tuple(normalize_text(artist) for artist in track.artists[:3]),
            normalize_text(track.album),
        )
        cached = match_cache.get(cache_key)
        if cached is None:
            cached = best_match_for_track(
                ytmusic=ytmusic,
                track=track,
                search_limit=args.search_limit,
                min_score=args.min_score,
            )
            match_cache[cache_key] = cached
        matches.append(cached)
        print_match_line(track, cached)

    matched_video_ids = [match.video_id for match in matches if match.accepted and match.video_id]
    if not matched_video_ids:
        report = build_report("liked_songs", metadata, None, tracks, matches)
        report["status"] = "skipped_no_matches"
        report["message"] = "No liked songs met the match threshold."
        report["destination"] = "ytmusic_liked_songs"
        print("No liked songs met the match threshold. Skipping YouTube Music likes.")
        return report

    liked_count = 0
    if args.dry_run:
        print("Dry run complete. No YouTube Music likes were applied.")
    else:
        liked_count = like_ytmusic_songs(ytmusic, matched_video_ids)
        print(f"Applied {liked_count} likes in YouTube Music.")

    report = build_report("liked_songs", metadata, None, tracks, matches)
    report["status"] = "dry_run" if args.dry_run else "liked"
    report["message"] = None
    report["destination"] = "ytmusic_liked_songs"
    report["applied_likes"] = liked_count

    unmatched_count = sum(1 for match in matches if not match.accepted)
    print(
        f"Summary: matched {len(matched_video_ids)}/{len(tracks)} liked songs, "
        f"unmatched {unmatched_count}."
    )
    return report


def summarize_runs(reports: list[dict[str, Any]], failures: list[dict[str, Any]]) -> dict[str, Any]:
    status_counts: dict[str, int] = {}
    matched_tracks = 0
    unmatched_tracks = 0
    applied_likes = 0
    for report in reports:
        status = str(report.get("status") or "unknown")
        status_counts[status] = status_counts.get(status, 0) + 1
        matched_tracks += int(report.get("matched_tracks") or 0)
        unmatched_tracks += int(report.get("unmatched_tracks") or 0)
        applied_likes += int(report.get("applied_likes") or 0)

    return {
        "mode": "batch",
        "total_runs": len(reports) + len(failures),
        "processed_runs": len(reports),
        "failed_runs": len(failures),
        "status_counts": status_counts,
        "matched_tracks": matched_tracks,
        "unmatched_tracks": unmatched_tracks,
        "applied_likes": applied_likes,
        "runs": reports,
        "failures": failures,
    }


def validate_args(args: argparse.Namespace) -> None:
    if args.setup_yt_browser:
        return

    needs_spotify_auth = bool(args.spotify_playlist or args.all_playlists or (args.liked_songs and not args.spotify_liked_json))
    if needs_spotify_auth and not args.spotify_client_id and not args.spotify_access_token:
        raise SystemExit(
            "Spotify auth is required. Pass --spotify-access-token or --spotify-client-id, "
            "or set SPOTIFY_ACCESS_TOKEN / SPOTIFY_CLIENT_ID."
        )

    if args.all_playlists and args.spotify_playlist:
        raise SystemExit("Pass either a specific spotify_playlist or --all-playlists, not both.")

    if not args.all_playlists and not args.spotify_playlist and not args.liked_songs:
        raise SystemExit(
            "spotify_playlist is required unless you use --all-playlists, --liked-songs, or --setup-yt-browser."
        )

    if (args.all_playlists or args.liked_songs) and (args.playlist_title or args.playlist_description):
        raise SystemExit(
            "--playlist-title and --playlist-description only apply to single-playlist runs."
        )


def migrate_playlist(args: argparse.Namespace) -> None:
    auth_path = resolve_yt_auth_path(args.yt_auth)
    ytmusic = create_ytmusic_client(auth_path)
    access_token = args.spotify_access_token
    needs_spotify_auth = bool(args.spotify_playlist or args.all_playlists or (args.liked_songs and not args.spotify_liked_json))
    if needs_spotify_auth and not access_token:
        access_token = authorize_spotify(
            client_id=args.spotify_client_id,
            redirect_uri=args.spotify_redirect_uri,
            open_browser=not args.no_open_browser,
        )
    cache: dict[tuple[str, tuple[str, ...], str], MatchResult] = {}
    reports: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    if args.all_playlists:
        playlists = fetch_spotify_playlists(access_token, args.playlist_limit)
        if playlists:
            print(f"Loaded {len(playlists)} Spotify playlists.")
            for index, playlist in enumerate(playlists, start=1):
                print()
                print(
                    f"=== Playlist {index}/{len(playlists)}: {playlist.name} "
                    f"({playlist.total_tracks or 0} tracks) ==="
                )
                try:
                    report = migrate_single_playlist(
                        ytmusic=ytmusic,
                        access_token=access_token,
                        playlist_id=playlist.playlist_id,
                        args=args,
                        match_cache=cache,
                    )
                    reports.append(report)
                except Exception as exc:
                    message = str(exc)
                    failures.append(
                        {
                            "spotify_playlist_id": playlist.playlist_id,
                            "spotify_playlist_name": playlist.name,
                            "error": message,
                        }
                    )
                    print(f"Failed playlist '{playlist.name}': {message}")
        elif not args.liked_songs:
            raise SystemExit("No Spotify playlists were found on the authenticated account.")
        else:
            print("No Spotify playlists were found on the authenticated account.")

    elif args.spotify_playlist:
        playlist_id = parse_spotify_playlist_id(args.spotify_playlist)
        report = migrate_single_playlist(
            ytmusic=ytmusic,
            access_token=access_token,
            playlist_id=playlist_id,
            args=args,
            match_cache=cache,
        )
        reports.append(report)

    if args.liked_songs:
        print()
        print("=== Spotify Liked Songs -> YouTube Music Liked Songs ===")
        try:
            report = migrate_liked_songs(
                ytmusic=ytmusic,
                access_token=access_token,
                args=args,
                match_cache=cache,
            )
            reports.append(report)
        except Exception as exc:
            message = str(exc)
            failures.append(
                {
                    "spotify_playlist_id": "liked_songs",
                    "spotify_playlist_name": "Liked Songs",
                    "error": message,
                }
            )
            print(f"Failed liked songs migration: {message}")

    if not reports and failures:
        raise SystemExit(f"All requested migrations failed. First error: {failures[0]['error']}")

    if args.all_playlists or args.liked_songs or len(reports) + len(failures) > 1:
        combined_report = summarize_runs(reports, failures)
        maybe_write_report(args.report_file, combined_report)
        print(
            "Account summary: "
            f"processed {combined_report['processed_runs']}/{combined_report['total_runs']} runs, "
            f"failed {combined_report['failed_runs']}, "
            f"matched {combined_report['matched_tracks']} tracks, "
            f"unmatched {combined_report['unmatched_tracks']}, "
            f"applied {combined_report['applied_likes']} likes."
        )
        return

    maybe_write_report(args.report_file, reports[0])


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.setup_yt_browser:
        auth_path = resolve_yt_auth_path(args.yt_auth)
        setup_yt_browser_auth(auth_path)
        return

    validate_args(args)
    migrate_playlist(args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Interrupted.")
