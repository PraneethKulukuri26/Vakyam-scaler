"""Tests for Phase 7 evaluation dataset validation, WER/CER metrics, runner, and reports."""

import csv
import json
from pathlib import Path

import pytest
from voice_engine.core.errors import ApplicationError

from evaluation.cli import main as eval_cli_main
from evaluation.dataset import load_dataset, validate_dataset
from evaluation.metrics import (
    NORMALIZED_PRESET,
    RAW_PRESET,
    NormalizationConfig,
    compute_cer,
    compute_rtf,
    compute_wer,
    evaluate_transcript_pair,
    normalize_text,
)
from evaluation.reports import write_evaluation_reports
from evaluation.runner import EvaluationRunConfig, FakeEvaluationProvider, run_evaluation

pytestmark = [pytest.mark.evaluation]

_DEV_MANIFEST = (
    Path(__file__).resolve().parents[2]
    / "evaluation"
    / "datasets"
    / "dev_fixture"
    / "manifest.json"
)


@pytest.mark.unit
def test_dataset_manifest_validation_json_jsonl_and_safety(tmp_path: Path) -> None:
    dataset = validate_dataset(_DEV_MANIFEST)
    assert dataset.dataset_name == "scalar_dev_fixture"
    assert dataset.is_synthetic_fixture is True
    assert len(dataset.samples) == 8
    assert {s.language for s in dataset.samples} == {
        "te",
        "hi",
        "ta",
        "kn",
        "ml",
        "en",
        "hi-en",
        "te-en",
    }

    # JSONL support with metadata header line + valid audio
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    wav_file = audio_dir / "s1.wav"
    wav_file.write_bytes(b"RIFFdata")
    jsonl_path = tmp_path / "dataset.jsonl"
    jsonl_path.write_text(
        json.dumps(
            {
                "dataset_name": "jsonl_test",
                "dataset_version": "0.1.0",
                "provenance": "unit test",
                "license": "CC0-1.0",
            }
        )
        + "\n"
        + json.dumps(
            {
                "sample_id": "s1",
                "audio_path": "audio/s1.wav",
                "audio_format": "wav",
                "duration_ms": 500,
                "language": "te",
                "reference_transcript": "హలో",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    loaded_jsonl = validate_dataset(jsonl_path)
    assert loaded_jsonl.dataset_name == "jsonl_test"
    assert loaded_jsonl.samples[0].sample_id == "s1"

    # Reject path traversal outside dataset directory
    bad_path_manifest = tmp_path / "bad_path.json"
    bad_path_manifest.write_text(
        json.dumps(
            {
                "dataset_name": "bad",
                "dataset_version": "1.0",
                "provenance": "test",
                "license": "CC0-1.0",
                "samples": [
                    {
                        "sample_id": "s1",
                        "audio_path": "../secret.wav",
                        "audio_format": "wav",
                        "duration_ms": 500,
                        "language": "en",
                        "reference_transcript": "hi",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="relative within the dataset directory"):
        load_dataset(bad_path_manifest)

    # Reject missing audio file
    missing_manifest = tmp_path / "missing.json"
    missing_manifest.write_text(
        json.dumps(
            {
                "dataset_name": "missing",
                "dataset_version": "1.0",
                "provenance": "test",
                "license": "CC0-1.0",
                "samples": [
                    {
                        "sample_id": "s1",
                        "audio_path": "audio/does_not_exist.wav",
                        "audio_format": "wav",
                        "duration_ms": 500,
                        "language": "en",
                        "reference_transcript": "hi",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(FileNotFoundError):
        validate_dataset(missing_manifest)


@pytest.mark.unit
def test_wer_cer_exact_edits_edge_cases_and_unicode_normalization() -> None:
    # Exact substitutions, deletions, insertions
    wer = compute_wer("one two three four", "one X three four five", normalization=RAW_PRESET)
    assert wer is not None
    assert (wer.substitutions, wer.deletions, wer.insertions) == (1, 0, 1)
    assert wer.reference_length == 4
    assert wer.rate == 0.5
    assert wer.exact_match is False

    # Empty reference does not divide by zero
    empty_ref = compute_wer("", "some words")
    assert empty_ref is not None
    assert empty_ref.rate is None
    assert empty_ref.insertions == 2

    # Non-empty reference with empty hypothesis -> 100% deletion error
    empty_hyp = compute_wer("hello world", "")
    assert empty_hyp is not None
    assert empty_hyp.rate == 1.0
    assert empty_hyp.deletions == 2

    # Unicode NFD vs NFC equivalence preserves Indic script meaning without distortion
    nfd_te = "\u0c28\u0c2e\u0c38\u0c4d\u0c15\u0c3e\u0c30\u0c02"
    nfc_te = "నమస్కారం"
    assert compute_wer(nfc_te, nfd_te, normalization=RAW_PRESET).rate == 0.0
    assert compute_cer(nfc_te, nfd_te, normalization=RAW_PRESET).rate == 0.0

    # Raw vs Normalized reported separately (case + punctuation preserved in raw)
    pair = evaluate_transcript_pair("Hello, Scalar!", "hello scalar")
    assert pair.exact_match_raw is False
    assert pair.raw_wer is not None and pair.raw_wer.rate > 0.0
    assert pair.exact_match_normalized is True
    assert pair.normalized_wer is not None and pair.normalized_wer.rate == 0.0

    # Digit normalization option converts non-ASCII Indic digits cleanly only when configured
    digit_cfg = NormalizationConfig(normalize_digits="ascii")
    assert normalize_text("संख्या १२३", digit_cfg) == "संख्या 123"

    assert compute_rtf(25, 500) == 0.05
    assert compute_rtf(25, 0) is None


@pytest.mark.unit
def test_code_mixed_scripts_and_non_empty_errors_preserved_without_translation() -> None:
    ref = "मेरा deployment आज ready है"
    hyp = "मेरा deployment कल ready है"
    metrics = evaluate_transcript_pair(ref, hyp, normalized_config=NORMALIZED_PRESET)
    assert metrics.raw_wer is not None
    assert metrics.raw_wer.substitutions == 1
    assert metrics.raw_wer.reference_length == 5
    assert metrics.raw_wer.rate == 0.2


@pytest.mark.asyncio
async def test_evaluation_runner_and_reports_with_fake_provider(tmp_path: Path) -> None:
    dataset = validate_dataset(_DEV_MANIFEST)
    hyps = {Path(s.audio_path).name: s.reference_transcript for s in dataset.samples}
    # Introduce one intentional substitution on Hinglish and one simulated provider failure on ml.
    hyps["dev_codemix_hi_en_01.wav"] = "मेरा deployment कल शाम को ready होगा"
    fake_provider = FakeEvaluationProvider(
        hypotheses_by_key=hyps,
        languages_by_key={
            Path(s.audio_path).name: s.language.split("-", 1)[0] for s in dataset.samples
        },
        failures_by_key={
            "dev_ml_01.wav": ApplicationError("Simulated eval sample failure", status_code=422)
        },
    )

    summary = await run_evaluation(
        _DEV_MANIFEST,
        config=EvaluationRunConfig(live=False),
        provider=fake_provider,
    )

    assert summary.evaluation_mode == "fake_provider"
    assert summary.live_evaluation_status.startswith("pending")
    assert summary.is_synthetic_fixture is True
    assert summary.sample_count == 8
    assert summary.successful_samples == 7
    assert summary.failed_samples == 1
    assert summary.raw_wer is not None and summary.raw_wer > 0.0
    assert summary.mode_sample_counts == {"codemix": 2, "transcribe": 6}
    assert any(g.group == "hi-en" and g.sample_count == 1 for g in summary.language_metrics)
    assert any(c.group == "clean_synthetic" for c in summary.condition_metrics)
    assert any(c.group == "noisy_synthetic" for c in summary.condition_metrics)

    paths = write_evaluation_reports(summary, tmp_path)
    assert paths.json_path.is_file()
    assert paths.csv_path.is_file()
    assert paths.markdown_path.is_file()

    md_text = paths.markdown_path.read_text(encoding="utf-8")
    assert "fake_provider" in md_text
    assert "synthetic_fixture=True" in md_text
    assert "SARVAM_API_KEY" in md_text  # Instructions/status note only, never real key value

    with paths.csv_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 8


@pytest.mark.asyncio
async def test_live_evaluation_refuses_without_explicit_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("RUN_LIVE_EVALUATION", raising=False)
    with pytest.raises(PermissionError, match="RUN_LIVE_EVALUATION=1"):
        await run_evaluation(_DEV_MANIFEST, config=EvaluationRunConfig(live=True))


def test_evaluation_cli_validate_and_run(tmp_path: Path) -> None:
    assert eval_cli_main(["validate", "--manifest", str(_DEV_MANIFEST)]) == 0
    assert (
        eval_cli_main(
            [
                "run",
                "--manifest",
                str(_DEV_MANIFEST),
                "--output-dir",
                str(tmp_path / "cli_out"),
            ]
        )
        == 0
    )
    assert (tmp_path / "cli_out" / "evaluation_report.json").is_file()
    assert (tmp_path / "cli_out" / "evaluation_report.csv").is_file()
    assert (tmp_path / "cli_out" / "evaluation_report.md").is_file()
