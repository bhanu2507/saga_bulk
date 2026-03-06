import json
import logging
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger()
LOGGER.setLevel(logging.INFO)


@dataclass
class ProcessingResult:
    youtube_url: str
    status: str
    s3_prefix: str | None = None
    mp3_s3_key: str | None = None
    lrc_s3_key: str | None = None
    error: str | None = None


def _json_response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def _sanitize_folder_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9-_]+", "_", name).strip("_")
    return cleaned or "untitled"


def _parse_event(event: dict[str, Any]) -> tuple[list[str], str]:
    raw_body = event.get("body") if isinstance(event, dict) else None
    if raw_body:
        body = json.loads(raw_body) if isinstance(raw_body, str) else raw_body
    else:
        body = event if isinstance(event, dict) else {}

    urls: list[str] = []
    if isinstance(body.get("url"), str):
        urls.append(body["url"])
    if isinstance(body.get("urls"), list):
        urls.extend([u for u in body["urls"] if isinstance(u, str)])

    bucket = body.get("bucket") or os.environ.get("TARGET_BUCKET")
    if not bucket:
        raise ValueError("Missing target bucket. Provide body.bucket or TARGET_BUCKET env var.")
    if not urls:
        raise ValueError("No YouTube URL provided. Send url or urls in JSON payload.")

    return urls, bucket


def _extract_audio_and_metadata(youtube_url: str, work_dir: Path) -> tuple[Path, str]:
    output_template = str(work_dir / "%(id)s.%(ext)s")
    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": output_template,
        "noplaylist": True,
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
        "quiet": True,
        "no_warnings": True,
    }

    import yt_dlp

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(youtube_url, download=True)

    video_id = info["id"]
    audio_path = work_dir / f"{video_id}.mp3"
    if not audio_path.exists():
        raise RuntimeError("Failed to extract MP3 audio")

    raw_title = str(info.get("title") or video_id)
    folder_name = f"{video_id}_{_sanitize_folder_name(raw_title)}"
    return audio_path, folder_name


def _format_lrc_timestamp(seconds: float) -> str:
    total_centiseconds = int(seconds * 100)
    minutes = total_centiseconds // 6000
    sec = (total_centiseconds % 6000) // 100
    centi = total_centiseconds % 100
    return f"[{minutes:02d}:{sec:02d}.{centi:02d}]"


def _create_lrc(audio_path: Path, lrc_path: Path, model_name: str = "small") -> None:
    import whisper

    model = whisper.load_model(model_name)
    transcription = model.transcribe(str(audio_path), task="transcribe")
    LOGGER.info("Whisper transcription result: %s", transcription)

    segments = transcription.get("segments", [])
    lines: list[str] = []
    for segment in segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        start = float(segment.get("start", 0.0))
        lines.append(f"{_format_lrc_timestamp(start)}{text}")

    if not lines:
        raise RuntimeError("No timestamped lyrics generated")

    lrc_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _remove_vocals(audio_path: Path, output_dir: Path) -> Path:
    import demucs.separate

    model_name = "htdemucs"
    args = [
        str(audio_path),
        "-o",
        str(output_dir),
        "-n",
        model_name,
        "--two-stems",
        "vocals",
        "--mp3",
    ]
    demucs.separate.main(args)
    
    # demucs creates a subdirectory with the model name and another with the track name
    track_name = audio_path.stem
    karaoke_path = output_dir / model_name / track_name / "no_vocals.mp3"

    if not karaoke_path.exists():
        # fallback to vocals.mp3 if no_vocals.mp3 is not produced (though --two-stems vocals should produce it)
        alt_path = output_dir / model_name / track_name / "vocals.mp3"
        if alt_path.exists():
             return alt_path
        raise RuntimeError(f"Vocal separation failed: {karaoke_path} not found.")

    return karaoke_path



def _upload_to_s3(bucket: str, prefix: str, mp3_path: Path, lrc_path: Path) -> tuple[str, str]:
    import boto3

    s3_client = boto3.client("s3")
    mp3_key = f"{prefix}/audio.mp3"
    lrc_key = f"{prefix}/lyrics.lrc"

    s3_client.upload_file(str(mp3_path), bucket, mp3_key)
    s3_client.upload_file(str(lrc_path), bucket, lrc_key)
    return mp3_key, lrc_key


def process_url(youtube_url: str, bucket: str) -> ProcessingResult:
    tmp_dir = Path(tempfile.mkdtemp(prefix="yt-karaoke-"))
    try:
        mp3_path, folder_name = _extract_audio_and_metadata(youtube_url, tmp_dir)
        lrc_path = tmp_dir / "lyrics.lrc"
        model_name = os.environ.get("WHISPER_MODEL", "small")
        _create_lrc(mp3_path, lrc_path, model_name=model_name)
        mp3_key, lrc_key = _upload_to_s3(bucket, folder_name, mp3_path, lrc_path)

        return ProcessingResult(
            youtube_url=youtube_url,
            status="success",
            s3_prefix=folder_name,
            mp3_s3_key=mp3_key,
            lrc_s3_key=lrc_key,
        )
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Failed to process URL: %s", youtube_url)
        return ProcessingResult(youtube_url=youtube_url, status="failed", error=str(exc))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def lambda_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    LOGGER.info("Incoming event: %s", event)

    try:
        urls, bucket = _parse_event(event)
    except (ValueError, json.JSONDecodeError) as exc:
        return _json_response(400, {"message": str(exc)})

    results = [process_url(url, bucket).__dict__ for url in urls]
    success_count = sum(1 for r in results if r["status"] == "success")

    status_code = 207 if success_count != len(results) else 200
    return _json_response(
        status_code,
        {
            "bucket": bucket,
            "requested": len(urls),
            "succeeded": success_count,
            "failed": len(urls) - success_count,
            "results": results,
        },
    )
