"""Repeatable STT evaluation and benchmarking framework for Scalar Voice Engine."""

from evaluation.dataset import EvaluationDataset, EvaluationSample, load_dataset, validate_dataset
from evaluation.metrics import (
    NORMALIZED_PRESET,
    RAW_PRESET,
    EditDistanceResult,
    NormalizationConfig,
    compute_cer,
    compute_rtf,
    compute_wer,
    evaluate_transcript_pair,
    normalize_text,
)
from evaluation.reports import write_evaluation_reports
from evaluation.runner import EvaluationRunConfig, EvaluationRunSummary, run_evaluation

__all__ = [
    "EditDistanceResult",
    "EvaluationDataset",
    "EvaluationRunConfig",
    "EvaluationRunSummary",
    "EvaluationSample",
    "NORMALIZED_PRESET",
    "NormalizationConfig",
    "RAW_PRESET",
    "compute_cer",
    "compute_rtf",
    "compute_wer",
    "evaluate_transcript_pair",
    "load_dataset",
    "normalize_text",
    "run_evaluation",
    "validate_dataset",
    "write_evaluation_reports",
]
