"""Configurable WER/CER scoring, explicit normalization rules, and RTF metrics."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any, Literal

_MULTI_SPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class NormalizationConfig:
    """Explicit, inspectable text normalization policy for WER/CER evaluation."""

    unicode_form: Literal["NFC", "NFKC", "none"] = "NFC"
    lowercase: bool = False
    strip_punctuation: bool = False
    collapse_whitespace: bool = True
    normalize_digits: Literal["none", "ascii"] = "none"


RAW_PRESET = NormalizationConfig(
    unicode_form="NFC",
    lowercase=False,
    strip_punctuation=False,
    collapse_whitespace=True,
    normalize_digits="none",
)

NORMALIZED_PRESET = NormalizationConfig(
    unicode_form="NFC",
    lowercase=True,
    strip_punctuation=True,
    collapse_whitespace=True,
    normalize_digits="none",
)


def normalize_text(text: str, config: NormalizationConfig = RAW_PRESET) -> str:
    """Apply explicit normalization rules without translation or linguistic rewriting."""
    processed = text
    if config.unicode_form != "none":
        processed = unicodedata.normalize(config.unicode_form, processed)

    if config.normalize_digits == "ascii":
        chars: list[str] = []
        for ch in processed:
            if ch.isdigit() and not ch.isascii():
                try:
                    chars.append(str(unicodedata.digit(ch)))
                except ValueError:
                    chars.append(ch)
            else:
                chars.append(ch)
        processed = "".join(chars)

    if config.strip_punctuation:
        processed = "".join(
            " " if unicodedata.category(ch).startswith("P") else ch for ch in processed
        )

    if config.lowercase:
        processed = processed.lower()

    if config.collapse_whitespace:
        processed = _MULTI_SPACE_RE.sub(" ", processed).strip()

    return processed


@dataclass(frozen=True)
class EditDistanceResult:
    """Levenshtein error rate and edit counts (S, D, I) for WER or CER."""

    rate: float | None
    substitutions: int
    deletions: int
    insertions: int
    reference_length: int
    hypothesis_length: int
    exact_match: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize breakdown cleanly for JSON reporting."""
        return asdict(self)


def _levenshtein_counts(
    ref_tokens: Sequence[str], hyp_tokens: Sequence[str]
) -> tuple[int, int, int]:
    """Compute minimum Levenshtein edit counts (S, D, I) with deterministic tie-breaking."""
    n = len(ref_tokens)
    m = len(hyp_tokens)
    prev = [(j, 0, 0, j) for j in range(m + 1)]

    for i in range(1, n + 1):
        ref_tok = ref_tokens[i - 1]
        curr = [(i, 0, i, 0)]
        for j in range(1, m + 1):
            if ref_tok == hyp_tokens[j - 1]:
                curr.append(prev[j - 1])
            else:
                sub = (prev[j - 1][0] + 1, prev[j - 1][1] + 1, prev[j - 1][2], prev[j - 1][3])
                delete = (prev[j][0] + 1, prev[j][1], prev[j][2] + 1, prev[j][3])
                insert = (curr[j - 1][0] + 1, curr[j - 1][1], curr[j - 1][2], curr[j - 1][3] + 1)
                curr.append(min((sub, delete, insert), key=lambda item: item[0]))
        prev = curr

    _, subs, dels, ins = prev[m]
    return subs, dels, ins


def _score_tokens(
    ref_tokens: Sequence[str],
    hyp_tokens: Sequence[str],
    *,
    exact_match: bool,
) -> EditDistanceResult:
    ref_len = len(ref_tokens)
    hyp_len = len(hyp_tokens)

    if ref_len == 0:
        # Never divide by zero when reference transcript is empty.
        return EditDistanceResult(
            rate=None,
            substitutions=0,
            deletions=0,
            insertions=hyp_len,
            reference_length=0,
            hypothesis_length=hyp_len,
            exact_match=exact_match,
        )

    subs, dels, ins = _levenshtein_counts(ref_tokens, hyp_tokens)
    rate = round((subs + dels + ins) / ref_len, 6)
    return EditDistanceResult(
        rate=rate,
        substitutions=subs,
        deletions=dels,
        insertions=ins,
        reference_length=ref_len,
        hypothesis_length=hyp_len,
        exact_match=exact_match,
    )


def compute_wer(
    reference: str | None,
    hypothesis: str | None,
    *,
    normalization: NormalizationConfig = RAW_PRESET,
) -> EditDistanceResult | None:
    """Compute Word Error Rate: (S + D + I) / N under explicit normalization."""
    if reference is None or hypothesis is None:
        return None
    norm_ref = normalize_text(reference, normalization)
    norm_hyp = normalize_text(hypothesis, normalization)
    ref_words = norm_ref.split() if norm_ref else []
    hyp_words = norm_hyp.split() if norm_hyp else []
    return _score_tokens(ref_words, hyp_words, exact_match=norm_ref == norm_hyp)


def compute_cer(
    reference: str | None,
    hypothesis: str | None,
    *,
    normalization: NormalizationConfig = RAW_PRESET,
    ignore_spaces: bool = False,
) -> EditDistanceResult | None:
    """Compute Character Error Rate: (S_c + D_c + I_c) / N_c under explicit normalization."""
    if reference is None or hypothesis is None:
        return None
    norm_ref = normalize_text(reference, normalization)
    norm_hyp = normalize_text(hypothesis, normalization)
    exact = norm_ref == norm_hyp
    ref_chars = list(norm_ref.replace(" ", "")) if ignore_spaces else list(norm_ref)
    hyp_chars = list(norm_hyp.replace(" ", "")) if ignore_spaces else list(norm_hyp)
    return _score_tokens(ref_chars, hyp_chars, exact_match=exact)


@dataclass(frozen=True)
class TranscriptComparisonMetrics:
    """Both raw and explicitly normalized WER/CER metrics for transparency."""

    raw_wer: EditDistanceResult | None
    raw_cer: EditDistanceResult | None
    normalized_wer: EditDistanceResult | None
    normalized_cer: EditDistanceResult | None
    exact_match_raw: bool
    exact_match_normalized: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize both raw and normalized metrics."""
        return {
            "raw_wer": self.raw_wer.to_dict() if self.raw_wer else None,
            "raw_cer": self.raw_cer.to_dict() if self.raw_cer else None,
            "normalized_wer": self.normalized_wer.to_dict() if self.normalized_wer else None,
            "normalized_cer": self.normalized_cer.to_dict() if self.normalized_cer else None,
            "exact_match_raw": self.exact_match_raw,
            "exact_match_normalized": self.exact_match_normalized,
        }


def evaluate_transcript_pair(
    reference: str | None,
    hypothesis: str | None,
    *,
    normalized_config: NormalizationConfig = NORMALIZED_PRESET,
) -> TranscriptComparisonMetrics:
    """Evaluate hypothesis against reference preserving original text and reporting both views."""
    raw_wer = compute_wer(reference, hypothesis, normalization=RAW_PRESET)
    raw_cer = compute_cer(reference, hypothesis, normalization=RAW_PRESET)
    norm_wer = compute_wer(reference, hypothesis, normalization=normalized_config)
    norm_cer = compute_cer(reference, hypothesis, normalization=normalized_config)
    return TranscriptComparisonMetrics(
        raw_wer=raw_wer,
        raw_cer=raw_cer,
        normalized_wer=norm_wer,
        normalized_cer=norm_cer,
        exact_match_raw=bool(raw_wer and raw_wer.exact_match),
        exact_match_normalized=bool(norm_wer and norm_wer.exact_match),
    )


def compute_rtf(processing_latency_ms: float | int, audio_duration_ms: float | int) -> float | None:
    """Compute Real-Time Factor (processing_time / audio_duration); guard against zero duration."""
    if audio_duration_ms <= 0:
        return None
    return round(float(processing_latency_ms) / float(audio_duration_ms), 6)
