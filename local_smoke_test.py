import argparse
import logging
import shutil
import tempfile
from pathlib import Path

from app import _create_lrc, _extract_audio_and_metadata, _remove_vocals

LOGGER = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Standalone smoke test: extract MP3 and LRC from one YouTube URL."
    )
    parser.add_argument("--url", required=True, help="YouTube URL to process")
    parser.add_argument(
        "--output-dir",
        default="local-output",
        help="Directory where output files are written",
    )
    parser.add_argument(
        "--model",
        default="tiny",
        help="Whisper model to use (default: tiny for faster local testing)",
    )
    return parser.parse_args()


def run(url: str, output_dir: Path, model: str) -> tuple[Path, Path, Path]:
    tmp_dir = Path(tempfile.mkdtemp(prefix="yt-karaoke-local-"))
    try:
        mp3_path, folder_name = _extract_audio_and_metadata(url, tmp_dir)
        lrc_path = tmp_dir / "lyrics.lrc"
        _create_lrc(mp3_path, lrc_path, model_name=model)
        
        # Remove vocals to create a karaoke version
        karaoke_path = _remove_vocals(mp3_path, tmp_dir)

        target_dir = output_dir / folder_name
        target_dir.mkdir(parents=True, exist_ok=True)
        final_mp3 = target_dir / "audio.mp3"
        final_lrc = target_dir / "lyrics.lrc"
        final_karaoke = target_dir / "karaoke.mp3"

        shutil.copy2(mp3_path, final_mp3)
        shutil.copy2(lrc_path, final_lrc)
        shutil.copy2(karaoke_path, final_karaoke)
        return final_mp3, final_lrc, final_karaoke
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = parse_args()

    try:
        mp3_file, lrc_file, karaoke_file = run(args.url, Path(args.output_dir), args.model)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Local smoke test failed")
        print(f"FAILED: {exc}")
        return 1

    print("SUCCESS")
    print(f"MP3: {mp3_file}")
    print(f"LRC: {lrc_file}")
    print(f"Karaoke MP3: {karaoke_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
