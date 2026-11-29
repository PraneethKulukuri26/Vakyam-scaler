"""Benchmark execution, accuracy metrics, and report generation."""

from benchmark.metrics import (
    ErrorBreakdown,
    TextAccuracyMetrics,
    compute_cer,
    compute_wer,
    evaluate_transcription,
)
from benchmark.report import format_terminal_report, generate_markdown_report
from benchmark.runner import BenchmarkRunResult, run_benchmark

__all__ = [
    "BenchmarkRunResult",
    "ErrorBreakdown",
    "TextAccuracyMetrics",
    "compute_cer",
    "compute_wer",
    "evaluate_transcription",
    "format_terminal_report",
    "generate_markdown_report",
    "run_benchmark",
]
