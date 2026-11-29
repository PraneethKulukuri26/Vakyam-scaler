"""Sequential STT benchmark runner orchestrating validation, execution, and saving."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from benchmark.metrics import TextAccuracyMetrics, evaluate_transcription
from benchmark.report import generate_markdown_report
from config.settings import Settings, load_settings
from providers.base import BaseSTTProvider, TranscriptionResult
from providers.groq_provider import GroqProvider
from providers.sarvam_provider import SarvamProvider
from utils.audio import AudioMetadata, preprocess_audio_to_wav, validate_audio_file
from utils.file_utils import ensure_directory, read_text_file, sanitize_for_output, write_json, write_text


@dataclass
class ProviderBenchmarkEntry:
    """Pairs a provider's TranscriptionResult with its computed accuracy metrics."""

    result: TranscriptionResult
    metrics: TextAccuracyMetrics

    def to_dict(self) -> Dict[str, Any]:
        """Serialize provider outcome and metrics for JSON output."""
        data = self.result.to_dict()
        data["metrics"] = self.metrics.to_dict()
        return data


@dataclass
class BenchmarkRunResult:
    """Complete output of a single benchmark run across providers."""

    test_id: str
    timestamp_iso: str
    timestamp_slug: str
    audio_metadata: AudioMetadata
    original_audio_path: str
    preprocessed_audio_path: Optional[str]
    language_config: Dict[str, Any]
    reference_supplied: bool
    reference_path: Optional[str]
    reference_text: Optional[str]
    preprocessing_seconds: float
    total_elapsed_seconds: float
    providers: Dict[str, ProviderBenchmarkEntry] = field(default_factory=dict)
    json_report_path: Optional[str] = None
    markdown_report_path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the entire benchmark run into a sanitized JSON dictionary."""
        return sanitize_for_output(
            {
                "test_id": self.test_id,
                "timestamp": self.timestamp_iso,
                "audio_filename": self.audio_metadata.filename,
                "audio_sha256": self.audio_metadata.sha256,
                "audio_metadata": self.audio_metadata.to_dict(),
                "original_audio_path": self.original_audio_path,
                "preprocessed_audio_path": self.preprocessed_audio_path,
                "language_config": self.language_config,
                "reference": {
                    "supplied": self.reference_supplied,
                    "path": self.reference_path,
                    "word_count": len(self.reference_text.split())
                    if self.reference_text and self.reference_text.strip()
                    else 0,
                    "char_count": len(self.reference_text.strip())
                    if self.reference_text and self.reference_text.strip()
                    else 0,
                },
                "timing": {
                    "preprocessing_seconds": self.preprocessing_seconds,
                    "provider_latencies_seconds": {
                        name: entry.result.latency_seconds
                        for name, entry in self.providers.items()
                    },
                    "total_elapsed_seconds": self.total_elapsed_seconds,
                },
                "providers": {
                    name: entry.to_dict() for name, entry in self.providers.items()
                },
            }
        )


def run_benchmark(
    audio_path: str | Path,
    *,
    language: Optional[str] = None,
    reference_path: Optional[str | Path] = None,
    mode: Optional[str] = None,
    keyterms: Optional[List[str]] = None,
    preprocess_wav: bool = False,
    output_dir: Optional[str | Path] = None,
    settings: Optional[Settings] = None,
    providers: Optional[List[BaseSTTProvider]] = None,
    save_results: bool = True,
) -> BenchmarkRunResult:
    """Execute the end-to-end sequential STT benchmark on a single audio input."""
    overall_start = time.perf_counter()
    active_settings = settings or load_settings()
    target_results_dir = ensure_directory(output_dir or active_settings.results_dir)

    now = datetime.now(timezone.utc)
    timestamp_iso = now.isoformat()
    timestamp_slug = now.strftime("%Y%m%d_%H%M%S")
    test_id = f"bench_{timestamp_slug}_{uuid.uuid4().hex[:8]}"

    # Step 1: Local preprocessing & audio validation (timed separately from API calls)
    preprocess_start = time.perf_counter()
    original_path = Path(audio_path)
    effective_audio_path = original_path
    preprocessed_path_str: Optional[str] = None

    # Validate original audio first before any optional explicit conversion.
    original_metadata = validate_audio_file(original_path)

    if preprocess_wav:
        converted_dir = target_results_dir / "preprocessed"
        effective_audio_path = preprocess_audio_to_wav(original_path, converted_dir)
        preprocessed_path_str = str(effective_audio_path.resolve())
        audio_metadata = validate_audio_file(effective_audio_path)
    else:
        audio_metadata = original_metadata

    reference_text: Optional[str] = None
    ref_path_str: Optional[str] = None
    reference_supplied = False
    if reference_path is not None:
        ref_file = Path(reference_path)
        reference_text = read_text_file(ref_file)
        ref_path_str = str(ref_file.resolve())
        reference_supplied = True

    preprocessing_seconds = round(time.perf_counter() - preprocess_start, 4)

    # Step 2: Instantiate providers if not injected (enables clean testing/mocking)
    active_mode = mode or active_settings.sarvam_mode
    provider_list: List[BaseSTTProvider]
    if providers is not None:
        provider_list = providers
    else:
        provider_list = [
            SarvamProvider(
                api_key=active_settings.sarvam_api_key,
                model=active_settings.sarvam_model,
                default_mode=active_mode,
                timeout_seconds=active_settings.request_timeout_seconds,
                max_duration_seconds=active_settings.sarvam_max_duration_seconds,
                max_file_size_bytes=active_settings.sarvam_max_file_size_bytes,
            ),
            GroqProvider(
                api_key=active_settings.groq_api_key,
                model=active_settings.groq_model,
                temperature=active_settings.groq_temperature,
                timeout_seconds=active_settings.request_timeout_seconds,
                max_file_size_bytes=active_settings.groq_max_file_size_bytes,
            ),
        ]

    # Step 3: Execute providers sequentially; isolate failures so others still run.
    provider_entries: Dict[str, ProviderBenchmarkEntry] = {}
    for provider in provider_list:
        try:
            result = provider.transcribe(
                effective_audio_path,
                language=language,
                mode=active_mode,
                keyterms=keyterms,
                audio_metadata=audio_metadata,
            )
        except Exception as exc:
            result = TranscriptionResult(
                provider=getattr(provider, "name", "unknown"),
                model=getattr(provider, "model", "unknown"),
                success=False,
                error=f"Unhandled provider exception: {exc}",
                error_type=type(exc).__name__,
            )

        if result.success and reference_text is not None:
            accuracy = evaluate_transcription(reference_text, result.transcript)
        else:
            accuracy = TextAccuracyMetrics(
                wer=None,
                cer=None,
                word_breakdown=None,
                char_breakdown=None,
            )

        provider_entries[result.provider] = ProviderBenchmarkEntry(
            result=result,
            metrics=accuracy,
        )

    total_elapsed_seconds = round(time.perf_counter() - overall_start, 4)

    language_config = {
        "mode": "explicit" if language else "auto",
        "requested_language": language or "auto",
        "sarvam_transcription_mode": active_mode,
        "keyterms_supplied": bool(keyterms),
    }

    run_result = BenchmarkRunResult(
        test_id=test_id,
        timestamp_iso=timestamp_iso,
        timestamp_slug=timestamp_slug,
        audio_metadata=audio_metadata,
        original_audio_path=str(original_path.resolve()),
        preprocessed_audio_path=preprocessed_path_str,
        language_config=language_config,
        reference_supplied=reference_supplied,
        reference_path=ref_path_str,
        reference_text=reference_text,
        preprocessing_seconds=preprocessing_seconds,
        total_elapsed_seconds=total_elapsed_seconds,
        providers=provider_entries,
    )

    if save_results:
        base_name = f"benchmark_{timestamp_slug}"
        json_path = target_results_dir / f"{base_name}.json"
        md_path = target_results_dir / f"{base_name}.md"
        # Avoid overwriting if two runs execute within the same second.
        if json_path.exists() or md_path.exists():
            suffix = uuid.uuid4().hex[:6]
            json_path = target_results_dir / f"{base_name}_{suffix}.json"
            md_path = target_results_dir / f"{base_name}_{suffix}.md"

        write_json(json_path, run_result.to_dict())
        run_result.json_report_path = str(json_path)

        md_content = generate_markdown_report(run_result)
        write_text(md_path, md_content)
        run_result.markdown_report_path = str(md_path)

    return run_result
