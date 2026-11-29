"""Repeatable STT evaluation runner over Voice Engine TranscriptionService."""

from __future__ import annotations

import math
import os
import statistics
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.transcription.dto import TranscriptionRequest
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import (
    build_audio_ingestion_service,
    build_audio_storage,
    build_stt_provider,
)
from voice_engine.core.errors import ScalarBaseError
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.transcription.entities import ProviderTranscript
from voice_engine.domain.transcription.ports import STTProvider
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)

from evaluation.dataset import EvaluationDataset, EvaluationSample, validate_dataset
from evaluation.metrics import (
    NORMALIZED_PRESET,
    NormalizationConfig,
    TranscriptComparisonMetrics,
    compute_rtf,
    evaluate_transcript_pair,
)


class FakeEvaluationProvider:
    """Deterministic fake STTProvider for repeatable, offline pipeline evaluation."""

    def __init__(
        self,
        *,
        hypotheses_by_key: dict[str, str] | None = None,
        languages_by_key: dict[str, str] | None = None,
        failures_by_key: dict[str, ScalarBaseError] | None = None,
        simulated_latency_ms: int = 12,
    ) -> None:
        self._hypotheses = hypotheses_by_key or {}
        self._languages = languages_by_key or {}
        self._failures = failures_by_key or {}
        self._simulated_latency_ms = simulated_latency_ms
        self._capabilities = ProviderCapabilities(
            provider_name="fake-eval",
            model="fake-eval-v1",
            supports_auto_language=True,
            supports_segments=True,
            supports_vocabulary_hints=True,
            max_duration_ms=30_000,
            supported_modes=frozenset(TranscriptionMode),
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Return advertised fake provider capabilities matching synchronous limits."""
        return self._capabilities

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript:
        """Return deterministic transcript keyed by filename or fallback placeholder."""
        key = audio.original_filename
        if key in self._failures:
            raise self._failures[key]
        active = options or TranscriptionOptions()
        transcript = self._hypotheses.get(key, "")
        detected_language = self._languages.get(key, active.language or "en")
        return ProviderTranscript(
            transcript=transcript,
            detected_language=detected_language,
            language_confidence=0.95,
            segments=None,
            provider_name=self._capabilities.provider_name,
            provider_model=self._capabilities.model,
            latency_ms=self._simulated_latency_ms,
        )


@dataclass(frozen=True)
class EvaluationRunConfig:
    """Controls provider mode, opt-in live guards, and normalization behavior."""

    live: bool = False
    max_samples: int | None = None
    normalized_config: NormalizationConfig = NORMALIZED_PRESET


@dataclass(frozen=True)
class SampleEvaluationResult:
    """Evaluation output for a single dataset sample."""

    sample_id: str
    language: str
    dialect: str | None
    recording_condition: str | None
    mode: str
    is_code_mixed: bool
    duration_ms: int
    success: bool
    error_category: str
    detected_language: str | None
    language_match: bool | None
    provider_latency_ms: int | None
    processing_latency_ms: int | None
    rtf: float | None
    reference_transcript: str
    hypothesis_transcript: str | None
    metrics: TranscriptComparisonMetrics | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize single-sample evaluation output."""
        data = asdict(self)
        data["metrics"] = self.metrics.to_dict() if self.metrics else None
        return data


@dataclass(frozen=True)
class GroupedMetrics:
    """Aggregated error rates and latency for a language or recording condition slice."""

    group: str
    sample_count: int
    successful_samples: int
    failed_samples: int
    raw_wer: float | None
    normalized_wer: float | None
    raw_cer: float | None
    normalized_cer: float | None
    exact_match_rate_raw: float | None
    exact_match_rate_normalized: float | None
    language_id_accuracy: float | None


@dataclass(frozen=True)
class EvaluationRunSummary:
    """Complete evaluation run report distinguishing mocked vs live runs."""

    evaluation_date: str
    evaluation_mode: Literal["fake_provider", "live_provider"]
    live_evaluation_status: str
    provider_name: str
    provider_model: str
    dataset_name: str
    dataset_version: str
    is_synthetic_fixture: bool
    normalization_policy: dict[str, Any]
    sample_count: int
    successful_samples: int
    failed_samples: int
    raw_wer: float | None
    normalized_wer: float | None
    raw_cer: float | None
    normalized_cer: float | None
    exact_match_rate_raw: float | None
    exact_match_rate_normalized: float | None
    language_metrics: list[GroupedMetrics]
    condition_metrics: list[GroupedMetrics]
    mode_sample_counts: dict[str, int]
    latency_stats_ms: dict[str, float | None]
    rtf_stats: dict[str, float | None]
    error_categories: dict[str, int]
    notes: list[str] = field(default_factory=list)
    sample_results: list[SampleEvaluationResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize complete evaluation summary to JSON-compatible dict."""
        return {
            "evaluation_date": self.evaluation_date,
            "evaluation_mode": self.evaluation_mode,
            "live_evaluation_status": self.live_evaluation_status,
            "provider_name": self.provider_name,
            "provider_model": self.provider_model,
            "dataset_name": self.dataset_name,
            "dataset_version": self.dataset_version,
            "is_synthetic_fixture": self.is_synthetic_fixture,
            "normalization_policy": self.normalization_policy,
            "sample_count": self.sample_count,
            "successful_samples": self.successful_samples,
            "failed_samples": self.failed_samples,
            "raw_wer": self.raw_wer,
            "normalized_wer": self.normalized_wer,
            "raw_cer": self.raw_cer,
            "normalized_cer": self.normalized_cer,
            "exact_match_rate_raw": self.exact_match_rate_raw,
            "exact_match_rate_normalized": self.exact_match_rate_normalized,
            "language_metrics": [asdict(item) for item in self.language_metrics],
            "condition_metrics": [asdict(item) for item in self.condition_metrics],
            "mode_sample_counts": self.mode_sample_counts,
            "latency_stats_ms": self.latency_stats_ms,
            "rtf_stats": self.rtf_stats,
            "error_categories": self.error_categories,
            "notes": self.notes,
            "sample_results": [item.to_dict() for item in self.sample_results],
        }


def _language_matches(sample: EvaluationSample, detected: str | None) -> bool | None:
    if not detected:
        return None
    det_base = detected.strip().lower().split("-", 1)[0]
    expected_candidates = (
        sample.expected_languages if sample.expected_languages else [sample.language]
    )
    normalized_expected = {item.strip().lower().split("-", 1)[0] for item in expected_candidates}
    return det_base in normalized_expected


def _micro_rate(
    items: list[SampleEvaluationResult],
    attr_getter: Any,
) -> float | None:
    total_edits = 0
    total_ref = 0
    for item in items:
        if not item.success or item.metrics is None:
            continue
        breakdown = attr_getter(item.metrics)
        if breakdown is None or breakdown.reference_length == 0:
            continue
        total_edits += breakdown.substitutions + breakdown.deletions + breakdown.insertions
        total_ref += breakdown.reference_length
    if total_ref == 0:
        return None
    return round(total_edits / total_ref, 6)


def _aggregate_group(group_name: str, items: list[SampleEvaluationResult]) -> GroupedMetrics:
    ok = [item for item in items if item.success]
    failed = len(items) - len(ok)
    raw_exact = (
        round(sum(1 for i in ok if i.metrics and i.metrics.exact_match_raw) / len(ok), 6)
        if ok
        else None
    )
    norm_exact = (
        round(sum(1 for i in ok if i.metrics and i.metrics.exact_match_normalized) / len(ok), 6)
        if ok
        else None
    )
    lang_checks = [i.language_match for i in ok if i.language_match is not None]
    lang_acc = (
        round(sum(1 for match in lang_checks if match) / len(lang_checks), 6)
        if lang_checks
        else None
    )
    return GroupedMetrics(
        group=group_name,
        sample_count=len(items),
        successful_samples=len(ok),
        failed_samples=failed,
        raw_wer=_micro_rate(items, lambda m: m.raw_wer),
        normalized_wer=_micro_rate(items, lambda m: m.normalized_wer),
        raw_cer=_micro_rate(items, lambda m: m.raw_cer),
        normalized_cer=_micro_rate(items, lambda m: m.normalized_cer),
        exact_match_rate_raw=raw_exact,
        exact_match_rate_normalized=norm_exact,
        language_id_accuracy=lang_acc,
    )


def _summarize_numbers(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"min": None, "mean": None, "median": None, "p95": None, "max": None}
    sorted_vals = sorted(values)
    p95_idx = min(len(sorted_vals) - 1, max(0, math.ceil(0.95 * len(sorted_vals)) - 1))
    return {
        "min": round(sorted_vals[0], 3),
        "mean": round(statistics.fmean(sorted_vals), 3),
        "median": round(statistics.median(sorted_vals), 3),
        "p95": round(sorted_vals[p95_idx], 3),
        "max": round(sorted_vals[-1], 3),
    }


def build_default_fake_provider(dataset: EvaluationDataset) -> FakeEvaluationProvider:
    """Create a deterministic fake provider keyed by manifest audio filenames."""
    hypotheses: dict[str, str] = {}
    languages: dict[str, str] = {}
    for sample in dataset.samples:
        filename = Path(sample.audio_path).name
        hypotheses[filename] = sample.reference_transcript
        languages[filename] = sample.language.split("-", 1)[0]
    return FakeEvaluationProvider(hypotheses_by_key=hypotheses, languages_by_key=languages)


async def run_evaluation(
    manifest_path: Path,
    *,
    config: EvaluationRunConfig | None = None,
    provider: STTProvider | None = None,
) -> EvaluationRunSummary:
    """Execute evaluation dataset through TranscriptionService without touching logs or keys."""
    active_cfg = config or EvaluationRunConfig()
    dataset = validate_dataset(manifest_path)
    base_dir = manifest_path.resolve().parent

    samples = dataset.samples
    if active_cfg.max_samples is not None and active_cfg.max_samples > 0:
        samples = samples[: active_cfg.max_samples]

    with tempfile.TemporaryDirectory(prefix="scalar-eval-") as temp_dir:
        if active_cfg.live:
            if os.getenv("RUN_LIVE_EVALUATION") != "1":
                raise PermissionError(
                    "Live Sarvam evaluation requires explicit RUN_LIVE_EVALUATION=1."
                )
            api_key = os.getenv("SARVAM_API_KEY", "").strip()
            if not api_key:
                raise PermissionError("SARVAM_API_KEY is missing; live evaluation cannot run.")
            settings = Settings(
                _env_file=None,
                audio_temp_directory=Path(temp_dir),
                sarvam_api_key=api_key,
            )
            storage = build_audio_storage(settings)
            ingestion = build_audio_ingestion_service(settings, storage=storage)
            active_provider = provider or build_stt_provider(settings, storage_reader=storage)
            eval_mode: Literal["fake_provider", "live_provider"] = "live_provider"
            live_status = "completed"
        else:
            settings = Settings(
                _env_file=None,
                audio_temp_directory=Path(temp_dir),
            )
            storage = build_audio_storage(settings)
            ingestion = build_audio_ingestion_service(settings, storage=storage)
            active_provider = provider or build_default_fake_provider(dataset)
            eval_mode = "fake_provider"
            live_status = (
                "pending (default fake-provider evaluation; pass live=True with "
                "RUN_LIVE_EVALUATION=1 and SARVAM_API_KEY to evaluate live Sarvam)"
            )

        service = TranscriptionService(audio_ingestion=ingestion, provider=active_provider)
        results: list[SampleEvaluationResult] = []
        error_counts: Counter[str] = Counter()

        for sample in samples:
            audio_file = (base_dir / sample.audio_path).resolve()
            mime_map = {
                "wav": "audio/wav",
                "mp3": "audio/mpeg",
                "m4a": "audio/mp4",
                "flac": "audio/flac",
            }
            mode_enum = TranscriptionMode(sample.mode)
            lang_hint = (
                None
                if sample.is_code_mixed and mode_enum == TranscriptionMode.CODEMIX
                else (sample.language.split("-", 1)[0])
            )
            try:
                with audio_file.open("rb") as stream:
                    req = TranscriptionRequest(
                        audio=IncomingAudioDTO(
                            stream=stream,
                            original_filename=audio_file.name,
                            declared_mime_type=mime_map.get(sample.audio_format),
                            declared_size_bytes=audio_file.stat().st_size,
                        ),
                        language=lang_hint,
                        auto_detect_language=lang_hint is None,
                        mode=mode_enum,
                        include_segments=False,
                    )
                    output = await service.transcribe(req)

                comparison = evaluate_transcript_pair(
                    sample.reference_transcript,
                    output.transcript,
                    normalized_config=active_cfg.normalized_config,
                )
                duration_ms = output.audio_metadata.get("duration_ms") or sample.duration_ms
                rtf = compute_rtf(output.processing_latency_ms, duration_ms)
                results.append(
                    SampleEvaluationResult(
                        sample_id=sample.sample_id,
                        language=sample.language,
                        dialect=sample.dialect,
                        recording_condition=sample.recording_condition,
                        mode=sample.mode,
                        is_code_mixed=sample.is_code_mixed,
                        duration_ms=int(duration_ms),
                        success=True,
                        error_category="none",
                        detected_language=output.detected_language,
                        language_match=_language_matches(sample, output.detected_language),
                        provider_latency_ms=output.provider_latency_ms,
                        processing_latency_ms=output.processing_latency_ms,
                        rtf=rtf,
                        reference_transcript=sample.reference_transcript,
                        hypothesis_transcript=output.transcript,
                        metrics=comparison,
                    )
                )
            except ScalarBaseError as exc:
                error_counts[exc.error_code] += 1
                results.append(
                    SampleEvaluationResult(
                        sample_id=sample.sample_id,
                        language=sample.language,
                        dialect=sample.dialect,
                        recording_condition=sample.recording_condition,
                        mode=sample.mode,
                        is_code_mixed=sample.is_code_mixed,
                        duration_ms=sample.duration_ms,
                        success=False,
                        error_category=exc.error_code,
                        detected_language=None,
                        language_match=None,
                        provider_latency_ms=None,
                        processing_latency_ms=None,
                        rtf=None,
                        reference_transcript=sample.reference_transcript,
                        hypothesis_transcript=None,
                        metrics=None,
                    )
                )

    overall = _aggregate_group("overall", results)
    by_language: dict[str, list[SampleEvaluationResult]] = defaultdict(list)
    by_condition: dict[str, list[SampleEvaluationResult]] = defaultdict(list)
    mode_counts: Counter[str] = Counter()

    for res in results:
        by_language[res.language].append(res)
        if res.recording_condition:
            by_condition[res.recording_condition].append(res)
        mode_counts[res.mode] += 1

    latencies = [
        float(r.processing_latency_ms) for r in results if r.processing_latency_ms is not None
    ]
    rtfs = [float(r.rtf) for r in results if r.rtf is not None]

    notes: list[str] = []
    if eval_mode == "fake_provider":
        notes.append(
            "Executed with a deterministic fake provider; latency and WER/CER do not reflect real "
            "upstream STT accuracy or network latency."
        )
    if dataset.is_synthetic_fixture:
        notes.append(
            "Dataset is a synthetic development fixture; do not infer real-world speech accuracy."
        )

    return EvaluationRunSummary(
        evaluation_date=datetime.now(UTC).isoformat(),
        evaluation_mode=eval_mode,
        live_evaluation_status=live_status,
        provider_name=active_provider.capabilities.provider_name,
        provider_model=active_provider.capabilities.model,
        dataset_name=dataset.dataset_name,
        dataset_version=dataset.dataset_version,
        is_synthetic_fixture=dataset.is_synthetic_fixture,
        normalization_policy=asdict(active_cfg.normalized_config),
        sample_count=len(results),
        successful_samples=overall.successful_samples,
        failed_samples=overall.failed_samples,
        raw_wer=overall.raw_wer,
        normalized_wer=overall.normalized_wer,
        raw_cer=overall.raw_cer,
        normalized_cer=overall.normalized_cer,
        exact_match_rate_raw=overall.exact_match_rate_raw,
        exact_match_rate_normalized=overall.exact_match_rate_normalized,
        language_metrics=[_aggregate_group(k, v) for k, v in sorted(by_language.items())],
        condition_metrics=[_aggregate_group(k, v) for k, v in sorted(by_condition.items())],
        mode_sample_counts=dict(sorted(mode_counts.items())),
        latency_stats_ms=_summarize_numbers(latencies),
        rtf_stats=_summarize_numbers(rtfs),
        error_categories=dict(sorted(error_counts.items())),
        notes=notes,
        sample_results=results,
    )
