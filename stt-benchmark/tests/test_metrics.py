"""Automated tests for WER, CER, empty reference handling, and Indic Unicode text."""

from __future__ import annotations

import pytest

from benchmark.metrics import compute_cer, compute_wer, evaluate_transcription


def test_exact_match_returns_zero_wer_and_cer() -> None:
    metrics = evaluate_transcription("hello world today", "hello world today")
    assert metrics.wer == 0.0
    assert metrics.cer == 0.0
    assert metrics.word_breakdown is not None
    assert metrics.word_breakdown.substitutions == 0
    assert metrics.word_breakdown.deletions == 0
    assert metrics.word_breakdown.insertions == 0


def test_wer_substitution_deletion_insertion() -> None:
    # Ref: "the cat sat on mat" (5 words)
    # Hyp: "the dog sat in the mat" -> 1 sub (cat->dog), 1 sub (on->in), 1 ins (the) => 3/5 = 0.6
    breakdown = compute_wer("the cat sat on mat", "the dog sat in the mat")
    assert breakdown is not None
    assert breakdown.reference_length == 5
    assert breakdown.substitutions == 2
    assert breakdown.deletions == 0
    assert breakdown.insertions == 1
    assert breakdown.rate == pytest.approx(0.6)


def test_wer_deletion_only() -> None:
    # Ref: 4 words, Hyp: 2 words -> 2 deletions => 0.5
    breakdown = compute_wer("one two three four", "one four")
    assert breakdown is not None
    assert breakdown.deletions == 2
    assert breakdown.substitutions == 0
    assert breakdown.insertions == 0
    assert breakdown.rate == pytest.approx(0.5)


def test_cer_calculation() -> None:
    # Ref: "abcd" (4 chars), Hyp: "abxd" -> 1 substitution => 0.25
    breakdown = compute_cer("abcd", "abxd")
    assert breakdown is not None
    assert breakdown.reference_length == 4
    assert breakdown.substitutions == 1
    assert breakdown.rate == pytest.approx(0.25)


def test_empty_or_none_reference_returns_none() -> None:
    assert compute_wer("", "some output") is None
    assert compute_wer("   \n\t ", "some output") is None
    assert compute_wer(None, "some output") is None

    assert compute_cer("", "some output") is None
    assert compute_cer("   \n\t ", "some output") is None
    assert compute_cer(None, "some output") is None

    metrics = evaluate_transcription("", "some output")
    assert metrics.wer is None
    assert metrics.cer is None


def test_none_hypothesis_returns_none() -> None:
    metrics = evaluate_transcription("reference text", None)
    assert metrics.wer is None
    assert metrics.cer is None


def test_empty_hypothesis_against_non_empty_reference() -> None:
    breakdown = compute_wer("one two three", "")
    assert breakdown is not None
    assert breakdown.deletions == 3
    assert breakdown.rate == pytest.approx(1.0)


def test_indic_unicode_and_codemixed_text_handling() -> None:
    # Telugu, Malayalam, Hindi + code-mixed English
    telugu_ref = "నమస్కారం మీరు ఎలా ఉన్నారు"
    telugu_hyp = "నమస్కారం మీరు బాగున్నారా"
    te_metrics = evaluate_transcription(telugu_ref, telugu_hyp)
    assert te_metrics.wer == pytest.approx(0.5)  # 2/4 words differ
    assert te_metrics.cer is not None and 0.0 < te_metrics.cer < 1.0

    malayalam_ref = "നമസ്കാരം സുഖമാണോ"
    assert compute_wer(malayalam_ref, malayalam_ref).rate == 0.0

    hindi_codemix_ref = "मेरा meeting कल morning को है"
    hindi_codemix_hyp = "मेरा meeting आज morning को है"
    hi_metrics = evaluate_transcription(hindi_codemix_ref, hindi_codemix_hyp)
    assert hi_metrics.wer == pytest.approx(1 / 6, abs=1e-5)
    assert hi_metrics.cer is not None and hi_metrics.cer > 0.0
