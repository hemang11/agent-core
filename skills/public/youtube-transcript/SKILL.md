---
name: youtube-transcript
description: Generate transcripts from YouTube videos. Use when the user wants a transcript, subtitles, captions, timestamped text, SRT, or a plain-text transcript from any YouTube URL or video ID, especially when the goal is to avoid loading a large transcript into model context or avoid unnecessary model-token spend.
---

# YouTube Transcript

Use the bundled script instead of manually scraping YouTube pages or pasting large transcripts into context.

## Quick Start

- Run `python3 <path-to-skill>/scripts/youtube_transcript.py --help`.
- Default behavior is a single hosted transcript-provider request path.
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
- The hosted provider can return timestamped segments, so `--timestamps` and `--format srt` are supported when the provider returns segmented transcript data.
- Manual-vs-auto caption metadata and YouTube-side translation controls are not exposed in this workflow.

## Token Discipline

- Keep transcripts in files whenever possible.
- If the user only needs a section, `rg` the transcript file for the relevant topic and quote that slice instead of loading the whole document.
- If the user wants a summary after extraction, summarize from the saved file rather than printing the entire transcript into the conversation first.
