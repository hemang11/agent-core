---
name: youtube-transcript
description: Generate transcripts from YouTube videos. Use when the user wants a transcript, subtitles, captions, timestamped text, SRT, or a plain-text transcript from any YouTube URL or video ID, especially when the goal is to avoid loading a large transcript into model context or avoid unnecessary model-token spend.
---

# YouTube Transcript

Use the bundled script instead of manually scraping YouTube pages or pasting large transcripts into context.

## Quick Start

- Run `python3 <path-to-skill>/scripts/youtube_transcript.py --help`.
- Default behavior is captions-first: it pulls manual captions when available, falls back to YouTube auto-captions when needed, and spends zero model tokens on that path.
- Prefer `--output /tmp/<video-id>.txt` for large transcripts so the result stays on disk instead of in the conversation.

Basic run:

```bash
python3 <path-to-skill>/scripts/youtube_transcript.py \
  "<youtube-url>" \
  --output /tmp/video_transcript.txt
```

Timestamped text:

```bash
python3 <path-to-skill>/scripts/youtube_transcript.py \
  "<youtube-url>" \
  --timestamps \
  --output /tmp/video_transcript.txt
```

SRT output:

```bash
python3 <path-to-skill>/scripts/youtube_transcript.py \
  "<youtube-url>" \
  --format srt \
  --output /tmp/video_transcript.srt
```

## Language And Track Selection

- Use `--language en` to prefer a specific caption language.
- Use `--list-tracks` to inspect available caption tracks before extracting.
- Use `--manual-only` when the user wants only human-created captions.
- Use `--translate-to en` when YouTube exposes a translatable caption track and the transcript should be translated during extraction.

List tracks:

```bash
python3 <path-to-skill>/scripts/youtube_transcript.py \
  "<youtube-url>" \
  --list-tracks
```

## Captionless Videos

When a video has no usable YouTube captions, opt into the expensive path explicitly:

```bash
OPENAI_API_KEY=... \
python3 <path-to-skill>/scripts/youtube_transcript.py \
  "<youtube-url>" \
  --fallback openai \
  --output /tmp/video_transcript.txt
```

Fallback rules:

- The OpenAI fallback only runs when captions are unavailable.
- The OpenAI fallback also covers caption-path failures such as YouTube bot checks or HTTP `429` blocks.
- It requires `yt-dlp` on `PATH` to fetch audio.
- `ffmpeg` is optional but recommended for large audio files because the script uses it to split oversized downloads into smaller chunks before transcription.
- The default fallback model is `gpt-4o-mini-transcribe` for low-cost transcription. Override with `--fallback-model` if the user wants a different transcription model.
- The fallback produces plain transcript text or JSON text only. If the user needs timestamps or SRT, prefer the YouTube captions path.

## Token Discipline

- Keep transcripts in files whenever possible.
- If the user only needs a section, `rg` the transcript file for the relevant topic and quote that slice instead of loading the whole document.
- If the user wants a summary after extraction, summarize from the saved file rather than printing the entire transcript into the conversation first.
