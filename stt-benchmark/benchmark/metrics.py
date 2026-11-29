"""Word Error Rate (WER) and Character Error Rate (CER) calculations."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional, Sequence, Tuple


@dataclass(frozen=True)
class ErrorBreakdown:
    """Levenshtein edit operations and normalized error rate."""

    rate: float
    substitutions: int
    deletions: int
    insertions: int
    reference_length: int
    hypothesis_length: int

    def to_dict(self) -> Dict[str, Any]:
        """Serialize breakdown to dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class TextAccuracyMetrics:
    """Combined WER and CER metrics for a single hypothesis against reference text."""

    wer: Optional[float]
    cer: Optional[float]
    word_breakdown: Optional[ErrorBreakdown]
    char_breakdown: Optional[ErrorBreakdown]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize metrics to dictionary."""
        return {
            "wer": self.wer,
            "cer": self.cer,
            "word_breakdown": self.word_breakdown.to_dict() if self.word_breakdown else None,
            "char_breakdown": self.char_breakdown.to_dict() if self.char_breakdown else None,
        }


def _canonicalize_unicode(text: str) -> str:
    """Apply Unicode NFC canonical composition without altering case or punctuation."""
    return unicodedata.normalize("NFC", text)


def _levenshtein_counts(
    ref_tokens: Sequence[Any],
    hyp_tokens: Sequence[Any],
) -> Tuple[int, int, int]:
    """Compute minimum-cost (substitutions, deletions, insertions) via DP.

    Follows standard Levenshtein edit distance where each S, D, I has unit cost.
    """
    n = len(ref_tokens)
    m = len(hyp_tokens)

    # dp[i][j] holds (total_cost, substitutions, deletions, insertions)
    prev_row = [(j, 0, 0, j) for j in range(m + 1)]

    for i in range(1, n + 1):
        ref_item = ref_tokens[i - 1]
        curr_row = [(i, 0, i, 0)]
        for j in range(1, m + 1):
            hyp_item = hyp_tokens[j - 1]
            if ref_item == hyp_item:
                curr_row.append(prev_row[j - 1])
            else:
                sub_cost, sub_s, sub_d, sub_i = prev_row[j - 1]
                del_cost, del_s, del_d, del_i = prev_row[j]
                ins_cost, ins_s, ins_d, ins_i = curr_row[j - 1]

                cand_sub = (sub_cost + 1, sub_s + 1, sub_d, sub_i)
                cand_del = (del_cost + 1, del_s, del_d + 1, del_i)
                cand_ins = (ins_cost + 1, ins_s, ins_d, ins_i + 1)

                best = min((cand_sub, cand_del, cand_ins), key=lambda x: x[0])
                curr_row.append(best)
        prev_row = curr_row

    _, substitutions, deletions, insertions = prev_row[m]
    return substitutions, deletions, insertions


def compute_wer(
    reference: Optional[str],
    hypothesis: Optional[str],
) -> Optional[ErrorBreakdown]:
    """Compute Word Error Rate: (S + D + I) / N_ref_words.

    Preserves raw transcript casing and punctuation; returns None when reference
    is missing/empty or hypothesis is missing.
    """
    if reference is None or hypothesis is None:
        return None

    ref_words = _canonicalize_unicode(reference).split()
    if not ref_words:
        return None

    hyp_words = _canonicalize_unicode(hypothesis).split()
    subs, dels, ins = _levenshtein_counts(ref_words, hyp_words)
    rate = round((subs + dels + ins) / len(ref_words), 6)

    return ErrorBreakdown(
        rate=rate,
        substitutions=subs,
        deletions=dels,
        insertions=ins,
        reference_length=len(ref_words),
        hypothesis_length=len(hyp_words),
    )


def compute_cer(
    reference: Optional[str],
    hypothesis: Optional[str],
) -> Optional[ErrorBreakdown]:
    """Compute Character Error Rate: (S + D + I) / N_ref_chars.

    Trims outer whitespace and collapses internal whitespace runs to single spaces
    without altering character case, punctuation, or Indic script marks.
    Returns None when reference is missing/empty or hypothesis is missing.
    """
    if reference is None or hypothesis is None:
        return None

    ref_clean = re.sub(r"\s+", " ", _canonicalize_unicode(reference).strip())
    if not ref_clean:
        return None

    hyp_clean = re.sub(r"\s+", " ", _canonicalize_unicode(hypothesis).strip())
    ref_chars = list(ref_clean)
    hyp_chars = list(hyp_clean)

    subs, dels, ins = _levenshtein_counts(ref_chars, hyp_chars)
    rate = round((subs + dels + ins) / len(ref_chars), 6)

    return ErrorBreakdown(
        rate=rate,
        substitutions=subs,
        deletions=dels,
        insertions=ins,
        reference_length=len(ref_chars),
        hypothesis_length=len(hyp_chars),
    )


def evaluate_transcription(
    reference: Optional[str],
    hypothesis: Optional[str],
) -> TextAccuracyMetrics:
    """Compute both WER and CER against an optional ground-truth reference."""
    word_breakdown = compute_wer(reference, hypothesis)
    char_breakdown = compute_cer(reference, hypothesis)
    return TextAccuracyMetrics(
        wer=word_breakdown.rate if word_breakdown is not None else None,
        cer=char_breakdown.rate if char_breakdown is not None else None,
        word_breakdown=word_breakdown,
        char_breakdown=char_breakdown,
    )
