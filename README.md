# YouTube Karaoke Ingest Lambda

AWS Lambda REST API (via API Gateway/SAM) that accepts one or many YouTube URLs, extracts MP3 audio, generates an LRC lyrics file with timestamps, and uploads both to S3.

## What it does

For each input URL:
1. Downloads best available audio from YouTube.
2. Converts audio to MP3 (192kbps) using `yt-dlp` + `ffmpeg`.
3. Runs Whisper transcription to generate timestamped lyric lines in `.lrc` format.
4. Uploads outputs to:
   - `s3://<bucket>/<video_id>_<sanitized_title>/audio.mp3`
   - `s3://<bucket>/<video_id>_<sanitized_title>/lyrics.lrc`

This supports **single URL** and **batch URL** inputs, so it can evolve into an “agent style” bulk processor.

## API contract

`POST /process`

### Request body

Single URL:
```json
{
  "url": "https://www.youtube.com/watch?v=...",
  "bucket": "my-target-bucket"
}
```

Multiple URLs:
```json
{
  "urls": [
    "https://www.youtube.com/watch?v=...",
    "https://www.youtube.com/watch?v=..."
  ],
  "bucket": "my-target-bucket"
}
```

Notes:
- `bucket` is optional if Lambda env var `TARGET_BUCKET` is set.

### Response

- `200` if all succeeded.
- `207` (multi-status) if mixed success/failure.
- `400` for bad request.

Example:
```json
{
  "bucket": "my-target-bucket",
  "requested": 2,
  "succeeded": 1,
  "failed": 1,
  "results": [
    {
      "youtube_url": "https://...",
      "status": "success",
      "s3_prefix": "abc123_song_title",
      "mp3_s3_key": "abc123_song_title/audio.mp3",
      "lrc_s3_key": "abc123_song_title/lyrics.lrc",
      "error": null
    },
    {
      "youtube_url": "https://...",
      "status": "failed",
      "error": "..."
    }
  ]
}
```

## Deploy (AWS SAM)

Prereqs:
- AWS CLI configured.
- AWS SAM CLI installed.
- `ffmpeg` binary available in Lambda runtime (recommended through a Lambda Layer).

Install dependencies for build:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Build and deploy:
```bash
sam build
sam deploy --guided
```

## Local invoke example

```bash
sam local invoke KaraokeProcessorFunction \
  --event events/sample-event.json
```

## Standalone local smoke test (no S3 upload)

Use this to validate core extraction/transcription for one URL before changing architecture.

Prereqs:
- `ffmpeg` installed and available on `PATH`
- Python deps installed from `requirements.txt`

Run:
```bash
python local_smoke_test.py \
  --url "https://www.youtube.com/watch?v=dQw4w9WgXcQ" \
  --model tiny \
  --output-dir local-output
```

Output files:
- `local-output/<video_id>_<sanitized_title>/audio.mp3`
- `local-output/<video_id>_<sanitized_title>/lyrics.lrc`

## Important implementation notes

- Whisper model download can be heavy and increase cold-start time. For production:
  - choose a smaller model (`tiny`/`base`) via `WHISPER_MODEL`, or
  - package model artifacts in a layer / container image.
- Processing multiple songs in a single Lambda invocation can hit runtime limits; if needed, split jobs via SQS + worker Lambda.
- Ensure legal and policy compliance for the source media you process.
