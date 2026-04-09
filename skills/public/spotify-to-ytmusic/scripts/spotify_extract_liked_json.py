#!/usr/bin/env python3
"""Extract import-ready tracks from Spotify liked-song JSON.

This reads the nested model used in Desktop/liked.json:
data.me.library.tracks.items[*].track.data

The output keeps only the fields needed for the YouTube Music importer and
also reports whether the source JSON looks partial.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


ANSI_ESCAPE_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")
CONTROL_RE = re.compile(r"[\x00-\x08\x0B-\x1F\x7F]")
DEFAULT_INPUT = Path.home() / "Desktop" / "liked.json"
DEFAULT_OUTPUT = Path.home() / "Desktop" / "liked_flat.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract relevant liked-song fields from a Spotify library JSON export."
    )
    parser.add_argument(
        "input_json",
        nargs="?",
        default=str(DEFAULT_INPUT),
        help=f"Path to the raw liked-song JSON. Default: {DEFAULT_INPUT}",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help=f"Path for the flattened JSON output. Default: {DEFAULT_OUTPUT}",
    )
    return parser


def sanitize_json_text(raw_text: str) -> str:
    sanitized = ANSI_ESCAPE_RE.sub("", raw_text)
    sanitized = CONTROL_RE.sub("", sanitized)
    return sanitized


def read_json(path: Path) -> dict[str, Any]:
    sanitized = sanitize_json_text(path.read_text(encoding="utf-8", errors="ignore"))
    return json.loads(sanitized)


def nested_get(data: dict[str, Any], *keys: str) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def artist_names(artist_items: Any) -> list[str]:
    if not isinstance(artist_items, list):
        return []
    names: list[str] = []
    for item in artist_items:
        if not isinstance(item, dict):
            continue
        name = nested_get(item, "profile", "name")
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
    return names


def spotify_id_from_uri(uri: Any) -> str | None:
    if not isinstance(uri, str):
        return None
    if uri.startswith("spotify:track:"):
        return uri.rsplit(":", 1)[-1]
    return None


def explicit_from_label(label: Any) -> bool | None:
    if not isinstance(label, str):
        return None
    upper = label.upper()
    if upper == "EXPLICIT":
        return True
    if upper == "NONE":
        return False
    return None


def coerce_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def build_track_record(index: int, item: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    track = item.get("track") or {}
    track_data = track.get("data") if isinstance(track, dict) else {}
    if not isinstance(track_data, dict):
        return None, "missing track.data"

    title = coerce_text(track_data.get("name"))
    if not title:
        return None, "missing title"

    artists = artist_names(nested_get(track_data, "artists", "items"))
    if not artists:
        artists = artist_names(nested_get(track_data, "albumOfTrack", "artists", "items"))
    if not artists:
        return None, "missing artists"

    duration_ms = nested_get(track_data, "duration", "totalMilliseconds")
    duration_seconds = duration_ms // 1000 if isinstance(duration_ms, int) else None

    return (
        {
            "index": index,
            "spotify_id": spotify_id_from_uri(track.get("_uri")) if isinstance(track, dict) else None,
            "title": title,
            "artists": artists,
            "album": coerce_text(nested_get(track_data, "albumOfTrack", "name")),
            "duration_seconds": duration_seconds,
            "explicit": explicit_from_label(nested_get(track_data, "contentRating", "label")),
            "added_at": coerce_text(nested_get(item, "addedAt", "isoString")),
        },
        None,
    )


def flatten_items(payload: dict[str, Any]) -> dict[str, Any]:
    tracks_node = nested_get(payload, "data", "me", "library", "tracks") or {}
    items = tracks_node.get("items") if isinstance(tracks_node, dict) else None
    if not isinstance(items, list):
        raise SystemExit("Could not find data.me.library.tracks.items in the input JSON.")

    tracks: list[dict[str, Any]] = []
    skipped_examples: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue

        record, skip_reason = build_track_record(index, item)
        if record is not None:
            tracks.append(record)
            continue

        if len(skipped_examples) < 10:
            skipped_examples.append(
                {
                    "index": index,
                    "spotify_uri": nested_get(item, "track", "_uri"),
                    "reason": skip_reason,
                }
            )

    source_total_count = tracks_node.get("totalCount") if isinstance(tracks_node, dict) else None
    source_items_count = len(items)
    is_partial_export = isinstance(source_total_count, int) and source_total_count > source_items_count

    return {
        "name": "Liked Songs",
        "description": "Flattened from Spotify library export JSON.",
        "spotify_url": "https://open.spotify.com/collection/tracks",
        "total_count": source_total_count if isinstance(source_total_count, int) else len(tracks),
        "source_items_count": source_items_count,
        "source_is_partial_export": is_partial_export,
        "extracted_count": len(tracks),
        "skipped_count": source_items_count - len(tracks),
        "skipped_examples": skipped_examples,
        "tracks": tracks,
    }


def main() -> None:
    args = build_parser().parse_args()
    input_path = Path(args.input_json).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()

    payload = read_json(input_path)
    flattened = flatten_items(payload)

    output_path.write_text(json.dumps(flattened, indent=2), encoding="utf-8")
    print(f"Wrote {flattened['extracted_count']} tracks to {output_path}")
    print(
        "Source summary:"
        f" total_count={flattened['total_count']}"
        f" items_in_json={flattened['source_items_count']}"
        f" skipped={flattened['skipped_count']}"
        f" partial_export={flattened['source_is_partial_export']}"
    )


if __name__ == "__main__":
    main()
