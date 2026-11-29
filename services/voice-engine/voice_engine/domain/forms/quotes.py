"""Check that a value's evidence quote really appears in what the person said.

This is the main defence against invented values: the AI must cite the exact words, and a
value whose words are not in the transcript is rejected.
"""

import difflib
import re
import unicodedata

QUOTE_MATCH_THRESHOLD = 0.85


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    # Keep Indic vowel signs (combining marks); drop only punctuation, symbols, and joiners.
    text = "".join(
        " " if unicodedata.category(ch)[0] in "PSZ" else ch
        for ch in text
        if ch not in "\u200c\u200d"
    )
    return re.sub(r"\s+", " ", text).strip()


def _words_close_together(q: str, t: str) -> bool:
    """Every quoted word occurs within a short stretch of the transcript.

    Covers light rewording by the AI ("she is 40" for "Sunitha is 40, she is ...") while still
    rejecting quotes assembled from words scattered across the conversation.
    """
    q_words, t_words = q.split(), t.split()
    if not 2 <= len(q_words) <= 12:
        return False
    span = 2 * len(q_words) + 2
    needed = set(q_words)
    for start in range(max(1, len(t_words) - len(q_words) + 1)):
        if needed <= set(t_words[start : start + span]):
            return True
    return False


_PART_JOINER = re.compile(r"\s*(?:\.{2,}|…|\s/\s)\s*")


def quote_in_transcript(quote: str | None, transcript: str) -> bool:
    """True when `quote` occurs in `transcript` exactly or with small speech-recognition noise.

    The AI sometimes joins separate parts of what was said with "..." (the item was said in one
    place, its price later). Then every part must be found on its own: nothing invented passes.
    """
    if not quote or not quote.strip():
        return False
    parts = [p for p in _PART_JOINER.split(quote) if _norm(p)]
    if len(parts) > 1:
        return all(_single_quote_in_transcript(p, transcript) for p in parts)
    return _single_quote_in_transcript(quote, transcript)


def _single_quote_in_transcript(quote: str, transcript: str) -> bool:
    q, t = _norm(quote), _norm(transcript)
    if not q or not t:
        return False
    if q in t:
        return True
    if _words_close_together(q, t):
        return True
    # Slide a window of similar length over the transcript and take the best match.
    window = len(q)
    best = 0.0
    step = max(1, window // 6)
    for start in range(0, max(1, len(t) - window + 1), step):
        segment = t[start : start + window + window // 5]
        best = max(best, difflib.SequenceMatcher(None, q, segment).ratio())
        if best >= QUOTE_MATCH_THRESHOLD:
            return True
    return False
