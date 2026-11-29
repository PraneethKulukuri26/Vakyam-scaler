"""CLI entrypoint for dataset validation and STT evaluation runs."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from evaluation.dataset import validate_dataset
from evaluation.reports import write_evaluation_reports
from evaluation.runner import EvaluationRunConfig, run_evaluation


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Scalar Voice Engine STT evaluation CLI.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    val_parser = subparsers.add_parser(
        "validate", help="Validate dataset manifest and audio files."
    )
    val_parser.add_argument(
        "--manifest", type=Path, required=True, help="Path to manifest JSON/JSONL."
    )

    run_parser = subparsers.add_parser("run", help="Execute evaluation against Voice Engine.")
    run_parser.add_argument(
        "--manifest", type=Path, required=True, help="Path to manifest JSON/JSONL."
    )
    run_parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/tmp/scalar-eval-reports"),
        help="Output directory for JSON/CSV/Markdown reports.",
    )
    run_parser.add_argument(
        "--live",
        action="store_true",
        help=(
            "Opt-in to live Sarvam provider (requires RUN_LIVE_EVALUATION=1 and SARVAM_API_KEY)."
        ),
    )
    run_parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Optional cap on number of samples executed.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run CLI command and return process exit code."""
    args = _build_parser().parse_args(argv)
    if args.command == "validate":
        dataset = validate_dataset(args.manifest)
        print(
            f"Valid dataset '{dataset.dataset_name}' v{dataset.dataset_version} "
            f"({len(dataset.samples)} sample(s), synthetic_fixture={dataset.is_synthetic_fixture})."
        )
        return 0

    if args.command == "run":
        cfg = EvaluationRunConfig(live=bool(args.live), max_samples=args.max_samples)
        summary = asyncio.run(run_evaluation(args.manifest, config=cfg))
        paths = write_evaluation_reports(summary, args.output_dir)
        print(
            f"Evaluation complete ({summary.evaluation_mode}): "
            f"{summary.successful_samples}/{summary.sample_count} succeeded, "
            f"raw_wer={summary.raw_wer}, norm_wer={summary.normalized_wer}, "
            f"live_status={summary.live_evaluation_status}"
        )
        print(f"Reports written: {paths.json_path}, {paths.csv_path}, {paths.markdown_path}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
