"""Provider-independent evaluation dataset manifest models and validator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

AudioFormatLiteral = Literal["wav", "mp3", "m4a", "flac"]
EvaluationModeLiteral = Literal["transcribe", "verbatim", "codemix", "translit", "translate"]


class EvaluationSample(BaseModel):
    """Single audio-transcript evaluation sample independent of provider details."""

    sample_id: str = Field(..., min_length=1, max_length=128)
    audio_path: str = Field(..., min_length=1)
    audio_format: AudioFormatLiteral
    duration_ms: int = Field(..., gt=0)
    language: str = Field(..., min_length=2, max_length=32)
    dialect: str | None = Field(default=None, max_length=64)
    recording_condition: str | None = Field(default=None, max_length=64)
    mode: EvaluationModeLiteral = "transcribe"
    is_code_mixed: bool = False
    expected_languages: list[str] | None = None
    reference_transcript: str
    notes: str | None = None

    @field_validator("sample_id", "language")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty.")
        return cleaned

    @field_validator("audio_path")
    @classmethod
    def _validate_relative_audio_path(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("audio_path must not be empty.")
        candidate = Path(cleaned)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ValueError("audio_path must be relative within the dataset directory.")
        return cleaned


class EvaluationDataset(BaseModel):
    """Manifest describing a versioned, provenance-tracked STT evaluation dataset."""

    dataset_name: str = Field(..., min_length=1)
    dataset_version: str = Field(..., min_length=1)
    provenance: str = Field(..., min_length=1)
    license: str = Field(..., min_length=1)
    is_synthetic_fixture: bool = False
    description: str | None = None
    samples: list[EvaluationSample] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _ensure_unique_sample_ids(self) -> EvaluationDataset:
        seen: set[str] = set()
        for sample in self.samples:
            if sample.sample_id in seen:
                raise ValueError(f"Duplicate sample_id '{sample.sample_id}' in dataset manifest.")
            seen.add(sample.sample_id)
        return self


def load_dataset(manifest_path: Path) -> EvaluationDataset:
    """Load an EvaluationDataset from a JSON or JSONL manifest file."""
    resolved = manifest_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Evaluation manifest does not exist: {manifest_path}")

    raw_text = resolved.read_text(encoding="utf-8")
    if resolved.suffix.lower() == ".jsonl":
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        if not lines:
            raise ValueError("JSONL manifest file is empty.")
        first_obj = json.loads(lines[0])
        if (
            isinstance(first_obj, dict)
            and "samples" not in first_obj
            and "dataset_name" in first_obj
        ):
            meta = dict(first_obj)
            meta["samples"] = [json.loads(line) for line in lines[1:]]
            return EvaluationDataset.model_validate(meta)
        sample_dicts = [json.loads(line) for line in lines]
        return EvaluationDataset.model_validate(
            {
                "dataset_name": resolved.stem,
                "dataset_version": "1.0.0",
                "provenance": "JSONL sample manifest",
                "license": "unspecified",
                "samples": sample_dicts,
            }
        )

    payload = json.loads(raw_text)
    return EvaluationDataset.model_validate(payload)


def validate_dataset(manifest_path: Path) -> EvaluationDataset:
    """Validate manifest schema plus referenced audio file existence and format suffix."""
    dataset = load_dataset(manifest_path)
    base_dir = manifest_path.resolve().parent

    for sample in dataset.samples:
        audio_file = (base_dir / sample.audio_path).resolve()
        if base_dir not in audio_file.parents:
            raise ValueError(f"Sample '{sample.sample_id}' audio path escapes manifest directory.")
        if not audio_file.is_file():
            raise FileNotFoundError(
                f"Audio file for sample '{sample.sample_id}' not found: {sample.audio_path}"
            )
        if audio_file.stat().st_size == 0:
            raise ValueError(f"Audio file for sample '{sample.sample_id}' is empty.")
        suffix = audio_file.suffix.lstrip(".").lower()
        if suffix != sample.audio_format:
            raise ValueError(
                f"Sample '{sample.sample_id}' extension '.{suffix}' does not match "
                f"declared audio_format '{sample.audio_format}'."
            )

    return dataset
