#!/usr/bin/env python3
"""Generate transcripts from YouTube videos with a captions-first workflow."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from html import unescape
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree


WATCH_URL_TEMPLATE = "https://www.youtube.com/watch?v={video_id}"
INNERTUBE_API_URL = "https://www.youtube.com/youtubei/v1/player?key={api_key}"
INNERTUBE_CONTEXT = {"client": {"clientName": "ANDROID", "clientVersion": "20.10.38"}}
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_OPENAI_MODEL = os.environ.get("OPENAI_TRANSCRIPTION_MODEL", "gpt-4o-mini-transcribe")
OPENAI_TRANSCRIPTIONS_URL = os.environ.get(
    "OPENAI_TRANSCRIPTIONS_URL",
    "https://api.openai.com/v1/audio/transcriptions",
)
MAX_OPENAI_UPLOAD_BYTES = 24 * 1024 * 1024


class TranscriptError(RuntimeError):
    """Expected transcript extraction failure."""


@dataclass
class CaptionTrack:
    base_url: str
    name: str
    language_code: str
    is_generated: bool
    is_translatable: bool
    vss_id: str
    sort_index: int


@dataclass
class Segment:
    start_ms: int
    duration_ms: int
    text: str


@dataclass
class YouTubeHttpClient:
    consent_cookie: str | None = None

    def get_text(self, url: str) -> str:
        headers = {
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        }
        if self.consent_cookie:
            headers["Cookie"] = f"CONSENT={self.consent_cookie}"
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
                return response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise TranscriptError(
                    "YouTube blocked this IP with HTTP 429 while requesting transcript data."
                ) from exc
            raise TranscriptError(f"HTTP {exc.code} while requesting {url}") from exc
        except urllib.error.URLError as exc:
            raise TranscriptError(f"Network error while requesting {url}: {exc.reason}") from exc

    def post_json(self, url: str, payload: dict) -> dict:
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/json",
        }
        if self.consent_cookie:
            headers["Cookie"] = f"CONSENT={self.consent_cookie}"
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise TranscriptError(
                    "YouTube blocked this IP with HTTP 429 while requesting transcript data."
                ) from exc
            detail = exc.read().decode("utf-8", errors="replace")
            raise TranscriptError(f"HTTP {exc.code} while requesting {url}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise TranscriptError(f"Network error while requesting {url}: {exc.reason}") from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a transcript from a YouTube video. "
            "Prefers YouTube captions first and only falls back to audio transcription "
            "when captions are unavailable."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("video", help="YouTube URL or 11-character video ID.")
    parser.add_argument(
        "--output",
        help="Write the transcript to this path. Defaults to stdout.",
    )
    parser.add_argument(
        "--format",
        choices=("txt", "srt", "json"),
        default="txt",
        help="Transcript output format.",
    )
    parser.add_argument(
        "--language",
        help="Preferred caption language code such as en, en-US, or hi.",
    )
    parser.add_argument(
        "--translate-to",
        help=(
            "Translate the selected YouTube caption track to this language code when "
            "YouTube exposes a translatable track."
        ),
    )
    parser.add_argument(
        "--timestamps",
        action="store_true",
        help="Include timestamps in txt output. Ignored for json because timestamps are always included.",
    )
    parser.add_argument(
        "--manual-only",
        action="store_true",
        help="Reject YouTube auto-generated captions.",
    )
    parser.add_argument(
        "--list-tracks",
        action="store_true",
        help="Print available caption tracks as JSON and exit.",
    )
    parser.add_argument(
        "--fallback",
        choices=("none", "openai"),
        default="none",
        help="Fallback path when no usable YouTube captions exist.",
    )
    parser.add_argument(
        "--fallback-model",
        default=DEFAULT_OPENAI_MODEL,
        help="Model used with the OpenAI transcription fallback.",
    )
    parser.add_argument(
        "--chunk-seconds",
        type=int,
        default=900,
        help=(
            "Chunk length for oversized fallback audio when ffmpeg is available. "
            "Ignored on the captions path."
        ),
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print selection and fallback details to stderr.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    video_id = extract_video_id(args.video)
    video_ref = f"https://www.youtube.com/watch?v={video_id}"

    try:
        caption_error: TranscriptError | None = None
        caption_tracks: list[CaptionTrack] = []
        try:
            caption_tracks = fetch_caption_tracks(video_id)
        except TranscriptError as exc:
            caption_error = exc

        if args.list_tracks:
            if caption_error:
                raise caption_error
            payload = [track_to_dict(track) for track in caption_tracks]
            write_output(json.dumps(payload, indent=2, ensure_ascii=False), args.output)
            return 0

        track = choose_caption_track(
            caption_tracks,
            preferred_language=args.language,
            manual_only=args.manual_only,
        )

        if track:
            try:
                if args.verbose:
                    print(
                        f"Using YouTube captions: {track.language_code} "
                        f"({'auto' if track.is_generated else 'manual'})",
                        file=sys.stderr,
                    )
                segments = fetch_caption_segments(track, translate_to=args.translate_to)
                rendered = render_transcript(
                    segments=segments,
                    output_format=args.format,
                    timestamps=args.timestamps,
                    metadata={
                        "video_id": video_id,
                        "video_url": video_ref,
                        "source": "youtube_captions",
                        "language_code": track.language_code,
                        "track_name": track.name,
                        "is_generated": track.is_generated,
                        "translated_to": args.translate_to,
                    },
                )
                write_output(rendered, args.output)
                return 0
            except TranscriptError as exc:
                caption_error = exc

        if args.fallback != "openai":
            if caption_error:
                raise caption_error
            if args.language:
                raise TranscriptError(
                    f"No caption track matched language {args.language}. "
                    "Re-run with --list-tracks or remove --language."
                )
            raise TranscriptError(
                "No usable YouTube captions were found. Re-run with --fallback openai "
                "if you want an audio transcription fallback."
            )

        if args.translate_to:
            raise TranscriptError(
                "--translate-to is only supported on the YouTube captions path. "
                "Remove it or use captions when available."
            )

        if args.verbose:
            if caption_error:
                print(
                    f"Caption path unavailable: {caption_error} "
                    "Falling back to OpenAI transcription.",
                    file=sys.stderr,
                )
            else:
                print("No captions found. Falling back to OpenAI transcription.", file=sys.stderr)

        transcript_text = transcribe_with_openai_fallback(
            video_ref=video_ref,
            language=args.language,
            model=args.fallback_model,
            chunk_seconds=args.chunk_seconds,
            verbose=args.verbose,
        )
        if args.format == "srt" or args.timestamps:
            raise TranscriptError(
                "Timestamped output is not supported with --fallback openai in this script. "
                "Use plain txt/json output or rely on YouTube captions when timestamps are required."
            )
        if args.format == "json":
            rendered = json.dumps(
                {
                    "video_id": video_id,
                    "video_url": video_ref,
                    "source": "openai_audio_fallback",
                    "language_code": args.language,
                    "timing_available": False,
                    "text": transcript_text,
                },
                indent=2,
                ensure_ascii=False,
            )
        else:
            rendered = transcript_text
        write_output(rendered, args.output)
        return 0
    except TranscriptError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def extract_video_id(raw: str) -> str:
    candidate = raw.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate):
        return candidate

    parsed = urllib.parse.urlparse(candidate)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m."):
        host = host[2:]

    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
        validate_video_id(video_id)
        return video_id

    if host in {"youtube.com", "music.youtube.com", "youtube-nocookie.com"} or host.endswith(
        ".youtube.com"
    ):
        query_video_id = urllib.parse.parse_qs(parsed.query).get("v", [None])[0]
        if query_video_id:
            validate_video_id(query_video_id)
            return query_video_id

        parts = [part for part in parsed.path.split("/") if part]
        for prefix in ("shorts", "embed", "live", "v"):
            if prefix in parts:
                index = parts.index(prefix)
                if index + 1 < len(parts):
                    video_id = parts[index + 1]
                    validate_video_id(video_id)
                    return video_id

    raise TranscriptError(f"Could not extract a YouTube video ID from: {raw}")


def validate_video_id(video_id: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise TranscriptError(f"Invalid YouTube video ID: {video_id}")


def fetch_caption_tracks(video_id: str) -> list[CaptionTrack]:
    client = YouTubeHttpClient()
    html = fetch_video_html(client, video_id)
    api_key = extract_innertube_api_key(html, video_id)
    player_response = client.post_json(
        INNERTUBE_API_URL.format(api_key=api_key),
        {"context": INNERTUBE_CONTEXT, "videoId": video_id},
    )
    assert_playability(player_response.get("playabilityStatus") or {}, video_id)
    captions = (player_response.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}
    caption_tracks = captions.get("captionTracks") or []
    if not caption_tracks:
        return []

    tracks: list[CaptionTrack] = []
    for index, track in enumerate(caption_tracks):
        name_data = track.get("name") or {}
        runs = name_data.get("runs") or []
        if runs:
            name = "".join(part.get("text", "") for part in runs).strip()
        else:
            name = (name_data.get("simpleText") or "").strip()

        tracks.append(
            CaptionTrack(
                base_url=track["baseUrl"],
                name=name or track.get("languageCode") or f"track-{index}",
                language_code=track.get("languageCode") or "",
                is_generated=track.get("kind") == "asr",
                is_translatable=bool(track.get("isTranslatable")),
                vss_id=track.get("vssId") or "",
                sort_index=index,
            )
        )

    return tracks


def fetch_video_html(client: YouTubeHttpClient, video_id: str) -> str:
    html = unescape(client.get_text(WATCH_URL_TEMPLATE.format(video_id=video_id)))
    if 'action="https://consent.youtube.com/s"' not in html:
        return html

    match = re.search(r'name="v" value="(.*?)"', html)
    if not match:
        raise TranscriptError("YouTube returned a consent page and the consent token was missing.")

    client.consent_cookie = f"YES+{match.group(1)}"
    html = unescape(client.get_text(WATCH_URL_TEMPLATE.format(video_id=video_id)))
    if 'action="https://consent.youtube.com/s"' in html:
        raise TranscriptError("YouTube kept serving a consent page after consent cookie setup.")
    return html


def extract_innertube_api_key(html: str, video_id: str) -> str:
    match = re.search(r'"INNERTUBE_API_KEY":\s*"([A-Za-z0-9_-]+)"', html)
    if match:
        return match.group(1)
    if 'class="g-recaptcha"' in html:
        raise TranscriptError(
            f"YouTube blocked transcript access for {video_id} behind a bot challenge."
        )
    raise TranscriptError("Could not find YouTube Innertube metadata on the watch page.")


def assert_playability(playability_status: dict, video_id: str) -> None:
    status = playability_status.get("status")
    if not status or status == "OK":
        return

    reason = playability_status.get("reason") or "Video is not playable."
    if status == "LOGIN_REQUIRED" and "bot" in reason.lower():
        raise TranscriptError(
            f"YouTube blocked transcript access for {video_id} with a bot check."
        )
    if status == "ERROR" and "video is unavailable" in reason.lower():
        raise TranscriptError(f"YouTube video {video_id} is unavailable.")

    subreasons = (
        (((playability_status.get("errorScreen") or {}).get("playerErrorMessageRenderer") or {})
        .get("subreason") or {})
        .get("runs")
        or []
    )
    details = " ".join(part.get("text", "").strip() for part in subreasons).strip()
    if details:
        raise TranscriptError(f"YouTube refused transcript access: {reason} {details}")
    raise TranscriptError(f"YouTube refused transcript access: {reason}")


def choose_caption_track(
    tracks: list[CaptionTrack],
    preferred_language: str | None,
    manual_only: bool,
) -> CaptionTrack | None:
    if manual_only:
        tracks = [track for track in tracks if not track.is_generated]
    if not tracks:
        return None

    preferred = normalize_language(preferred_language)
    ranked = sorted(
        tracks,
        key=lambda track: (
            language_score(track.language_code, preferred),
            0 if track.is_generated else 1,
            -track.sort_index,
        ),
        reverse=True,
    )

    best = ranked[0]
    if preferred and language_score(best.language_code, preferred) < 0:
        return None
    return best


def normalize_language(language: str | None) -> str | None:
    if not language:
        return None
    return language.replace("_", "-").strip().lower()


def language_score(candidate: str, preferred: str | None) -> int:
    if not preferred:
        return 0
    normalized_candidate = normalize_language(candidate)
    if normalized_candidate == preferred:
        return 3
    if not normalized_candidate:
        return -1
    candidate_base = normalized_candidate.split("-", 1)[0]
    preferred_base = preferred.split("-", 1)[0]
    if candidate_base == preferred_base:
        return 2
    return -1


def fetch_caption_segments(track: CaptionTrack, translate_to: str | None) -> list[Segment]:
    url = track.base_url.replace("&fmt=srv3", "")
    if translate_to:
        if not track.is_translatable:
            raise TranscriptError(
                f"Caption track {track.language_code} is not translatable on YouTube."
            )
        url = with_query_override(url, {"tlang": translate_to})

    raw = fetch_url_text(url)
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise TranscriptError("YouTube returned an unreadable transcript payload.") from exc

    segments: list[Segment] = []
    last_text = None

    for element in root.findall("text"):
        text = normalize_text(unescape(element.text or ""))
        if not text or text == last_text:
            continue
        last_text = text
        segments.append(
            Segment(
                start_ms=int(float(element.attrib.get("start", "0")) * 1000),
                duration_ms=int(float(element.attrib.get("dur", "0")) * 1000),
                text=text,
            )
        )

    if not segments:
        raise TranscriptError("YouTube returned a caption track, but no transcript text was found.")
    return segments


def fetch_url_text(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise TranscriptError("YouTube blocked transcript access with HTTP 429.") from exc
        raise TranscriptError(f"HTTP {exc.code} while requesting {url}") from exc
    except urllib.error.URLError as exc:
        raise TranscriptError(f"Network error while requesting {url}: {exc.reason}") from exc


def with_query_override(url: str, updates: dict[str, str]) -> str:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    for key, value in updates.items():
        query[key] = [value]
    new_query = urllib.parse.urlencode(query, doseq=True)
    return urllib.parse.urlunparse(parsed._replace(query=new_query))


def normalize_text(value: str) -> str:
    value = value.replace("\xa0", " ")
    value = value.replace("\n", " ")
    return re.sub(r"\s+", " ", value).strip()


def render_transcript(
    segments: list[Segment],
    output_format: str,
    timestamps: bool,
    metadata: dict,
) -> str:
    if output_format == "json":
        payload = dict(metadata)
        payload["segments"] = [asdict(segment) for segment in segments]
        return json.dumps(payload, indent=2, ensure_ascii=False)
    if output_format == "srt":
        return render_srt(segments)
    return render_txt(segments, timestamps=timestamps)


def render_txt(segments: list[Segment], timestamps: bool) -> str:
    if timestamps:
        return "\n".join(
            f"[{format_clock(segment.start_ms)}] {segment.text}" for segment in segments
        )

    paragraphs: list[str] = []
    buffer: list[str] = []
    prev_end = None
    char_count = 0

    for segment in segments:
        gap = None if prev_end is None else segment.start_ms - prev_end
        should_break = bool(buffer) and (
            (gap is not None and gap >= 3500) or char_count + len(segment.text) > 700
        )
        if should_break:
            paragraphs.append(" ".join(buffer).strip())
            buffer = []
            char_count = 0

        buffer.append(segment.text)
        char_count += len(segment.text) + 1
        prev_end = segment.start_ms + segment.duration_ms

    if buffer:
        paragraphs.append(" ".join(buffer).strip())

    return "\n\n".join(paragraphs)


def render_srt(segments: list[Segment]) -> str:
    rows = []
    for index, segment in enumerate(segments, start=1):
        end_ms = segment.start_ms + max(segment.duration_ms, 1000)
        rows.append(
            "\n".join(
                (
                    str(index),
                    f"{format_srt_time(segment.start_ms)} --> {format_srt_time(end_ms)}",
                    segment.text,
                )
            )
        )
    return "\n\n".join(rows)


def format_clock(total_ms: int) -> str:
    total_seconds = max(total_ms, 0) // 1000
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def format_srt_time(total_ms: int) -> str:
    total_ms = max(total_ms, 0)
    total_seconds, milliseconds = divmod(total_ms, 1000)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"


def write_output(content: str, output_path: str | None) -> None:
    if output_path:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
        return
    sys.stdout.write(content)
    if not content.endswith("\n"):
        sys.stdout.write("\n")


def track_to_dict(track: CaptionTrack) -> dict:
    return {
        "name": track.name,
        "language_code": track.language_code,
        "is_generated": track.is_generated,
        "is_translatable": track.is_translatable,
        "vss_id": track.vss_id,
    }


def transcribe_with_openai_fallback(
    video_ref: str,
    language: str | None,
    model: str,
    chunk_seconds: int,
    verbose: bool,
) -> str:
    ensure_openai_env()
    audio_path = download_audio(video_ref, verbose=verbose)
    audio_files = prepare_audio_chunks(audio_path, chunk_seconds=chunk_seconds, verbose=verbose)
    transcripts = [
        transcribe_audio_file(audio_file, model=model, language=language, verbose=verbose)
        for audio_file in audio_files
    ]
    return "\n\n".join(text.strip() for text in transcripts if text.strip()).strip()


def ensure_openai_env() -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        raise TranscriptError("OPENAI_API_KEY is required for --fallback openai.")


def download_audio(video_ref: str, verbose: bool) -> Path:
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        raise TranscriptError(
            "yt-dlp is required for --fallback openai but was not found on PATH."
        )

    temp_dir = Path(tempfile.mkdtemp(prefix="youtube-transcript-"))
    output_template = str(temp_dir / "%(id)s.%(ext)s")
    command = [
        ytdlp,
        "--no-playlist",
        "--quiet",
        "--no-warnings",
        "-f",
        "bestaudio[ext=m4a]/bestaudio",
        "-o",
        output_template,
        video_ref,
    ]
    run_command(command, "yt-dlp download failed")

    files = sorted(path for path in temp_dir.iterdir() if path.is_file())
    if not files:
        raise TranscriptError("yt-dlp completed but no audio file was downloaded.")
    if verbose:
        print(f"Downloaded audio to {files[0]}", file=sys.stderr)
    return files[0]


def prepare_audio_chunks(audio_path: Path, chunk_seconds: int, verbose: bool) -> list[Path]:
    if audio_path.stat().st_size <= MAX_OPENAI_UPLOAD_BYTES:
        return [audio_path]

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise TranscriptError(
            "Downloaded audio exceeds the OpenAI upload limit and ffmpeg/ffprobe "
            "are not available to split it into chunks."
        )

    duration_seconds = probe_duration_seconds(audio_path, ffprobe)
    if duration_seconds <= 0:
        raise TranscriptError("Could not determine audio duration for chunking.")

    chunk_dir = audio_path.parent / "chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)

    parts = []
    part_index = 0
    start = 0
    while start < duration_seconds:
        part_index += 1
        part_path = chunk_dir / f"{audio_path.stem}-part-{part_index:03d}.m4a"
        command = [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-ss",
            str(start),
            "-i",
            str(audio_path),
            "-t",
            str(chunk_seconds),
            "-c",
            "copy",
            str(part_path),
        ]
        run_command(command, "ffmpeg chunking failed")
        if not part_path.exists() or part_path.stat().st_size == 0:
            raise TranscriptError("ffmpeg did not produce a valid audio chunk.")
        parts.append(part_path)
        start += chunk_seconds

    if verbose:
        print(f"Split audio into {len(parts)} chunk(s).", file=sys.stderr)
    return parts


def probe_duration_seconds(audio_path: Path, ffprobe: str) -> int:
    command = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(audio_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise TranscriptError(result.stderr.strip() or "ffprobe failed.")
    payload = json.loads(result.stdout)
    raw_duration = ((payload.get("format") or {}).get("duration")) or 0
    return int(float(raw_duration))


def transcribe_audio_file(
    audio_path: Path,
    model: str,
    language: str | None,
    verbose: bool,
) -> str:
    if verbose:
        print(f"Transcribing {audio_path.name} with {model}", file=sys.stderr)

    body, content_type = build_multipart_payload(
        fields={
            "model": model,
            "response_format": "json",
            **({"language": language} if language else {}),
        },
        file_field_name="file",
        file_path=audio_path,
    )
    headers = {
        "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}",
        "Content-Type": content_type,
    }
    request = urllib.request.Request(
        OPENAI_TRANSCRIPTIONS_URL,
        data=body,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS * 4) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        message = exc.read().decode("utf-8", errors="replace")
        raise TranscriptError(f"OpenAI transcription failed: HTTP {exc.code} {message}") from exc
    except urllib.error.URLError as exc:
        raise TranscriptError(f"OpenAI transcription request failed: {exc.reason}") from exc

    text = (payload.get("text") or "").strip()
    if not text:
        raise TranscriptError("OpenAI transcription returned an empty transcript.")
    return text


def build_multipart_payload(
    fields: dict[str, str],
    file_field_name: str,
    file_path: Path,
) -> tuple[bytes, str]:
    boundary = f"----CodexBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []

    for key, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode("utf-8")
        )

    filename = file_path.name
    mime_type = guess_mime_type(file_path)
    file_bytes = file_path.read_bytes()
    chunks.append(f"--{boundary}\r\n".encode("utf-8"))
    chunks.append(
        (
            f'Content-Disposition: form-data; name="{file_field_name}"; '
            f'filename="{filename}"\r\n'
            f"Content-Type: {mime_type}\r\n\r\n"
        ).encode("utf-8")
    )
    chunks.append(file_bytes)
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)
    return body, f"multipart/form-data; boundary={boundary}"


def guess_mime_type(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".m4a":
        return "audio/mp4"
    if suffix == ".mp3":
        return "audio/mpeg"
    if suffix == ".wav":
        return "audio/wav"
    return "application/octet-stream"


def run_command(command: Iterable[str], failure_message: str) -> None:
    result = subprocess.run(list(command), capture_output=True, text=True, check=False)
    if result.returncode != 0:
        details = result.stderr.strip() or result.stdout.strip() or failure_message
        raise TranscriptError(f"{failure_message}: {details}")


if __name__ == "__main__":
    raise SystemExit(main())
