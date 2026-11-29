"""Terminal and Markdown report formatting for STT benchmark runs."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from benchmark.runner import BenchmarkRunResult, ProviderBenchmarkEntry


def _fmt_rate(value: Optional[float]) -> str:
    """Format a WER/CER float as a percentage, or 'N/A' when unavailable."""
    if value is None:
        return "N/A"
    return f"{value * 100:.2f}% ({value:.4f})"


def _fmt_latency(value: Optional[float]) -> str:
    """Format latency in seconds, or 'N/A' when unavailable."""
    if value is None:
        return "N/A"
    return f"{value:.3f}s"


def _fmt_status(entry: Optional[ProviderBenchmarkEntry]) -> str:
    if entry is None:
        return "N/A"
    return "SUCCESS" if entry.result.success else f"FAILED ({entry.result.error_type or 'Error'})"


def _fmt_language(entry: Optional[ProviderBenchmarkEntry]) -> str:
    if entry is None or not entry.result.language:
        return "N/A"
    return entry.result.language


def _fmt_metric_wer(entry: Optional[ProviderBenchmarkEntry]) -> str:
    if entry is None or not entry.result.success:
        return "N/A"
    return _fmt_rate(entry.metrics.wer)


def _fmt_metric_cer(entry: Optional[ProviderBenchmarkEntry]) -> str:
    if entry is None or not entry.result.success:
        return "N/A"
    return _fmt_rate(entry.metrics.cer)


def _build_comparison_rows(
    sarvam: Optional[ProviderBenchmarkEntry],
    groq: Optional[ProviderBenchmarkEntry],
) -> list[tuple[str, str, str]]:
    return [
        ("Status", _fmt_status(sarvam), _fmt_status(groq)),
        ("Detected language", _fmt_language(sarvam), _fmt_language(groq)),
        (
            "Latency",
            _fmt_latency(sarvam.result.latency_seconds if sarvam else None),
            _fmt_latency(groq.result.latency_seconds if groq else None),
        ),
        ("WER", _fmt_metric_wer(sarvam), _fmt_metric_wer(groq)),
        ("CER", _fmt_metric_cer(sarvam), _fmt_metric_cer(groq)),
    ]


def _render_markdown_table(rows: list[tuple[str, str, str]]) -> str:
    lines = [
        "| Metric | Sarvam Saaras v4 | Groq Whisper |",
        "| --- | --- | --- |",
    ]
    for metric, sarvam_val, groq_val in rows:
        lines.append(f"| {metric} | {sarvam_val} | {groq_val} |")
    return "\n".join(lines)


def _render_terminal_table(rows: list[tuple[str, str, str]]) -> str:
    headers = ("Metric", "Sarvam Saaras v4", "Groq Whisper")
    all_rows = [headers] + rows
    col_widths = [
        max(len(str(row[idx])) for row in all_rows) for idx in range(3)
    ]

    def fmt_row(row: tuple[str, str, str]) -> str:
        return (
            f"| {row[0]:<{col_widths[0]}} "
            f"| {row[1]:<{col_widths[1]}} "
            f"| {row[2]:<{col_widths[2]}} |"
        )

    sep = (
        f"|{'-' * (col_widths[0] + 2)}"
        f"|{'-' * (col_widths[1] + 2)}"
        f"|{'-' * (col_widths[2] + 2)}|"
    )
    lines = [fmt_row(headers), sep]
    for row in rows:
        lines.append(fmt_row(row))
    return "\n".join(lines)


def format_terminal_report(run_result: BenchmarkRunResult) -> str:
    """Format benchmark summary, comparison table, and full transcripts for terminal."""
    meta = run_result.audio_metadata
    sarvam = run_result.providers.get("sarvam")
    groq = run_result.providers.get("groq")
    rows = _build_comparison_rows(sarvam, groq)

    duration_str = f"{meta.duration_seconds:.2f}s" if meta.duration_seconds is not None else "N/A"
    sample_rate_str = f"{meta.sample_rate_hz} Hz" if meta.sample_rate_hz is not None else "N/A"
    channels_str = str(meta.channels) if meta.channels is not None else "N/A"

    lines = [
        "=" * 78,
        f"STT Benchmark Report  |  Test ID: {run_result.test_id}",
        "=" * 78,
        f"Timestamp          : {run_result.timestamp_iso}",
        f"Audio File         : {meta.filename} ({meta.format.upper()}, {meta.file_size_mb:.4f} MB)",
        f"Audio Properties   : Duration={duration_str}, Sample Rate={sample_rate_str}, Channels={channels_str}",
        f"Audio SHA-256      : {meta.sha256}",
        f"Language Config    : {run_result.language_config.get('requested_language')} "
        f"({run_result.language_config.get('mode')})",
        f"Reference Text     : {'Supplied' if run_result.reference_supplied else 'Not supplied'}",
        f"Preprocessing Time : {run_result.preprocessing_seconds:.4f}s",
        f"Total Elapsed Time : {run_result.total_elapsed_seconds:.4f}s",
        "",
        _render_terminal_table(rows),
        "",
        "--- Full Transcripts ---",
    ]

    for label, key in [("Sarvam AI (saaras:v4)", "sarvam"), ("Groq (whisper-large-v3-turbo)", "groq")]:
        entry = run_result.providers.get(key)
        lines.append(f"\n[{label}]")
        if entry is None:
            lines.append("  Not executed.")
        elif entry.result.success:
            lines.append(entry.result.transcript if entry.result.transcript is not None else "")
        else:
            lines.append(f"  ERROR ({entry.result.error_type}): {entry.result.error}")

    if run_result.reference_supplied:
        lines.append("\n[Reference Transcript]")
        lines.append(
            run_result.reference_text.strip()
            if run_result.reference_text and run_result.reference_text.strip()
            else "(empty reference file)"
        )

    if run_result.json_report_path or run_result.markdown_report_path:
        lines.append("\n--- Saved Reports ---")
        if run_result.json_report_path:
            lines.append(f"JSON     : {run_result.json_report_path}")
        if run_result.markdown_report_path:
            lines.append(f"Markdown : {run_result.markdown_report_path}")

    lines.append("=" * 78)
    return "\n".join(lines)


def generate_markdown_report(run_result: BenchmarkRunResult) -> str:
    """Generate the complete human-readable Markdown benchmark report."""
    meta = run_result.audio_metadata
    sarvam = run_result.providers.get("sarvam")
    groq = run_result.providers.get("groq")
    rows = _build_comparison_rows(sarvam, groq)

    duration_str = f"{meta.duration_seconds:.2f}s" if meta.duration_seconds is not None else "N/A"
    sample_rate_str = f"{meta.sample_rate_hz} Hz" if meta.sample_rate_hz is not None else "N/A"
    channels_str = str(meta.channels) if meta.channels is not None else "N/A"
    bit_depth_str = f"{meta.bit_depth}-bit" if meta.bit_depth is not None else "N/A"

    sarvam_latency = _fmt_latency(sarvam.result.latency_seconds if sarvam else None)
    groq_latency = _fmt_latency(groq.result.latency_seconds if groq else None)

    sections = [
        f"# STT Benchmark Report — `{run_result.test_id}`",
        "",
        "## 1. Run Metadata",
        "",
        f"- **Test ID:** `{run_result.test_id}`",
        f"- **Timestamp (UTC):** `{run_result.timestamp_iso}`",
        f"- **Audio Filename:** `{meta.filename}`",
        f"- **Audio SHA-256:** `{meta.sha256}`",
        f"- **Audio Format / Size:** `{meta.format}` / `{meta.file_size_bytes}` bytes (`{meta.file_size_mb:.4f}` MB)",
        f"- **Audio Properties:** Duration `{duration_str}`, Sample Rate `{sample_rate_str}`, Channels `{channels_str}`, Bit Depth `{bit_depth_str}`",
        f"- **Language Configuration:** `{run_result.language_config.get('requested_language')}` (`{run_result.language_config.get('mode')}`)",
        f"- **Sarvam Mode:** `{run_result.language_config.get('sarvam_transcription_mode')}`",
        f"- **Preprocessed Copy Used:** `{run_result.preprocessed_audio_path or 'No (original audio submitted unchanged)'}`",
        "",
        "## 2. Timing Breakdown",
        "",
        "| Stage | Duration |",
        "| --- | --- |",
        f"| Local preprocessing & validation | {run_result.preprocessing_seconds:.4f}s |",
        f"| Sarvam API request latency | {sarvam_latency} |",
        f"| Groq API request latency | {groq_latency} |",
        f"| Total elapsed benchmark time | {run_result.total_elapsed_seconds:.4f}s |",
        "",
        "> **Note:** API latency varies based on network conditions, provider load, audio duration, and server location.",
        "",
        "## 3. Provider Comparison",
        "",
        _render_markdown_table(rows),
        "",
        "## 4. Transcripts",
        "",
    ]

    for heading, key in [
        ("Sarvam AI — Saaras v4 (`saaras:v4`)", "sarvam"),
        ("Groq — Whisper Large v3 Turbo (`whisper-large-v3-turbo`)", "groq"),
    ]:
        entry = run_result.providers.get(key)
        sections.append(f"### {heading}")
        sections.append("")
        if entry is None:
            sections.append("_Provider was not executed._")
        elif entry.result.success:
            transcript_text = entry.result.transcript if entry.result.transcript is not None else ""
            sections.append("```text")
            sections.append(transcript_text)
            sections.append("```")
            if entry.metrics.word_breakdown is not None:
                wb = entry.metrics.word_breakdown
                sections.append(
                    f"- **WER Breakdown:** `S={wb.substitutions}, D={wb.deletions}, "
                    f"I={wb.insertions}, N_ref={wb.reference_length}`"
                )
            if entry.metrics.char_breakdown is not None:
                cb = entry.metrics.char_breakdown
                sections.append(
                    f"- **CER Breakdown:** `S={cb.substitutions}, D={cb.deletions}, "
                    f"I={cb.insertions}, N_ref={cb.reference_length}`"
                )
        else:
            sections.append(
                f"**Error (`{entry.result.error_type or 'Error'}`):** {entry.result.error}"
            )
        sections.append("")

    if run_result.reference_supplied:
        sections.extend(
            [
                "### Ground-Truth Reference Transcript",
                "",
                "```text",
                run_result.reference_text.strip()
                if run_result.reference_text and run_result.reference_text.strip()
                else "(empty reference file)",
                "```",
                "",
            ]
        )
    else:
        sections.extend(
            [
                "> No reference transcript was supplied, so WER and CER are reported as `N/A`.",
                "",
            ]
        )

    sections.extend(
        [
            "## 5. Manual Evaluation",
            "",
            "Use this checklist to record qualitative observations across Indian-language speech, accents, and code-switching:",
            "",
            "- **Correctly recognised words:** _TBD_",
            "- **Incorrectly recognised words:** _TBD_",
            "- **Names and locations:** _TBD_",
            "- **Numbers and quantities:** _TBD_",
            "- **Code-switching:** _TBD_",
            "- **Accent-related errors:** _TBD_",
            "- **Missing words:** _TBD_",
            "- **Hallucinated words:** _TBD_",
            "",
        ]
    )

    return "\n".join(sections)
