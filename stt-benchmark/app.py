"""Lightweight local HTTP server for recording voice and running STT benchmarks."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import re
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from benchmark.runner import run_benchmark
from config.settings import PROJECT_ROOT, Settings, load_settings
from utils.audio import AudioValidationError, COMMON_SUPPORTED_FORMATS
from utils.file_utils import ensure_directory, sanitize_for_output, write_text

UI_HTML_PATH = PROJECT_ROOT / "ui" / "index.html"
MAX_REQUEST_BYTES = 40 * 1024 * 1024  # Allows ~25MB audio base64-encoded (~33MB)


def _safe_filename(raw_name: str) -> str:
    """Sanitize an uploaded/recorded filename to a safe basename with valid suffix."""
    base = Path(raw_name or "recording.wav").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    if not cleaned or cleaned.startswith("."):
        return "recording.wav"
    return cleaned


def handle_benchmark_payload(
    payload: Dict[str, Any],
    *,
    settings: Settings,
    samples_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Decode uploaded/recorded audio, persist unchanged copy, and execute benchmark."""
    audio_b64 = payload.get("audio_base64")
    if not audio_b64 or not isinstance(audio_b64, str):
        raise ValueError("Missing 'audio_base64' audio payload.")

    try:
        audio_bytes = base64.b64decode(audio_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 audio payload: {exc}") from exc

    if not audio_bytes:
        raise AudioValidationError("Audio payload is empty (0 bytes).")

    safe_name = _safe_filename(str(payload.get("filename") or "recording.wav"))
    suffix = Path(safe_name).suffix.lower() or ".wav"
    if suffix not in COMMON_SUPPORTED_FORMATS:
        supported = ", ".join(sorted(COMMON_SUPPORTED_FORMATS))
        raise AudioValidationError(
            f"Unsupported audio format '{suffix}'. Supported: {supported}"
        )

    recordings_dir = ensure_directory(samples_dir or (PROJECT_ROOT / "samples" / "recordings"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    stem = Path(safe_name).stem
    audio_path = recordings_dir / f"{stem}_{stamp}{suffix}"
    audio_path.write_bytes(audio_bytes)

    reference_text = payload.get("reference_text")
    reference_path: Optional[Path] = None
    if isinstance(reference_text, str) and reference_text.strip():
        reference_path = recordings_dir / f"{stem}_{stamp}.txt"
        write_text(reference_path, reference_text)

    language = payload.get("language")
    if isinstance(language, str):
        language = language.strip() or None
    else:
        language = None

    mode = payload.get("mode")
    if isinstance(mode, str):
        mode = mode.strip() or "transcribe"
    else:
        mode = "transcribe"

    run_result = run_benchmark(
        audio_path=audio_path,
        language=language,
        reference_path=reference_path,
        mode=mode,
        settings=settings,
    )

    return sanitize_for_output(
        {
            "result": run_result.to_dict(),
            "saved_audio_path": str(audio_path),
            "json_report_path": run_result.json_report_path,
            "markdown_report_path": run_result.markdown_report_path,
        }
    )


def create_handler(
    *,
    settings: Settings,
    html_path: Path = UI_HTML_PATH,
    samples_dir: Optional[Path] = None,
) -> type[BaseHTTPRequestHandler]:
    """Create a request handler class bound to settings and paths."""

    class BenchmarkUIHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, body: Dict[str, Any]) -> None:
            encoded = json.dumps(sanitize_for_output(body), ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def _send_html(self, status: int, html: str) -> None:
            encoded = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format: str, *args: Any) -> None:
            # Keep server output concise and never log request payloads.
            return

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                if not html_path.exists():
                    self._send_json(
                        HTTPStatus.NOT_FOUND, {"error": "UI template not found."}
                    )
                    return
                self._send_html(HTTPStatus.OK, html_path.read_text(encoding="utf-8"))
                return

            if path == "/api/health":
                self._send_json(HTTPStatus.OK, settings.credential_status())
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path != "/api/benchmark":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
                return

            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length."})
                return

            if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
                self._send_json(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE
                    if content_length > MAX_REQUEST_BYTES
                    else HTTPStatus.BAD_REQUEST,
                    {"error": "Request payload empty or exceeds maximum allowed size."},
                )
                return

            raw_body = self.rfile.read(content_length)
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON body: {exc}"})
                return

            if not isinstance(payload, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON body must be an object."})
                return

            try:
                response_data = handle_benchmark_payload(
                    payload,
                    settings=settings,
                    samples_dir=samples_dir,
                )
            except (AudioValidationError, ValueError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Benchmark execution error: {exc}"},
                )
                return

            self._send_json(HTTPStatus.OK, response_data)

    return BenchmarkUIHandler


def main(argv: Optional[list[str]] = None) -> int:
    """Start the local voice-recording STT benchmark web server."""
    parser = argparse.ArgumentParser(
        prog="app.py",
        description="Launch local web UI to record voice and benchmark Sarvam vs Groq STT.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000).")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the browser tab on startup.",
    )
    args = parser.parse_args(argv)

    settings = load_settings()
    handler_cls = create_handler(settings=settings)
    server = ThreadingHTTPServer((args.host, args.port), handler_cls)
    url = f"http://{args.host}:{args.port}/"
    print(f"STT Benchmark Voice Recorder UI running at {url}")
    print("Press Ctrl+C to stop.")

    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
