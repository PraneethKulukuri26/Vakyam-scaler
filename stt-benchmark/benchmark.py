"""CLI entrypoint for benchmarking Sarvam Saaras v4 vs Groq Whisper Large v3 Turbo."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from benchmark.report import format_terminal_report
from benchmark.runner import run_benchmark
from config.settings import load_settings
from utils.audio import AudioValidationError


def _configure_utf8_stdio() -> None:
    """Ensure stdout/stderr can print Indic Unicode characters on Windows terminals."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="benchmark.py",
        description=(
            "Benchmark Sarvam AI (Saaras v4) and Groq (Whisper Large v3 Turbo) "
            "sequentially on the exact same Indian-language or code-mixed audio file."
        ),
        epilog=(
            "Examples:\n"
            "  python benchmark.py samples/test_audio.wav\n"
            "  python benchmark.py samples/test_audio.wav --language te\n"
            "  python benchmark.py samples/test_audio.wav --language ml --reference samples/test_audio.txt\n"
            "  python benchmark.py samples/test_audio.wav --language hi"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "audio_file",
        help="Path to the input audio file (WAV, MP3, M4A, FLAC, OGG, WEBM, MP4).",
    )
    parser.add_argument(
        "-l",
        "--language",
        default=None,
        help=(
            "Optional spoken language hint (e.g., te, ml, hi, ta, en, or te-IN). "
            "Omit for automatic language detection (default)."
        ),
    )
    parser.add_argument(
        "-r",
        "--reference",
        default=None,
        help="Optional path to UTF-8 ground-truth transcript file for WER/CER calculation.",
    )
    parser.add_argument(
        "--mode",
        default="transcribe",
        choices=["transcribe", "verbatim", "codemix", "translit"],
        help="Sarvam Saaras v4 transcription mode (default: transcribe).",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default=None,
        help="Directory where JSON and Markdown reports will be saved (default: results/).",
    )
    parser.add_argument(
        "--preprocess-wav",
        action="store_true",
        help=(
            "Explicitly convert input audio to 16 kHz mono PCM WAV via ffmpeg "
            "into a separate file before sending to both providers (original preserved)."
        ),
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI main function returning process exit code."""
    _configure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    settings = load_settings(
        results_dir=Path(args.output_dir) if args.output_dir else None
    )

    missing_creds = settings.validate_credentials()
    if missing_creds:
        print("Configuration warnings:", file=sys.stderr)
        for warning in missing_creds.values():
            print(f"  - {warning}", file=sys.stderr)
        print("", file=sys.stderr)

    try:
        run_result = run_benchmark(
            audio_path=args.audio_file,
            language=args.language,
            reference_path=args.reference,
            mode=args.mode,
            preprocess_wav=args.preprocess_wav,
            output_dir=args.output_dir,
            settings=settings,
        )
    except (AudioValidationError, FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"Benchmark aborted: {exc}", file=sys.stderr)
        return 1

    print(format_terminal_report(run_result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
