"""Deterministic coercion of spoken/AI values into a field's type.

The AI already converts most number words to digits; this layer makes the result safe and
consistent: Indic digits, lakh/crore, units, Indian-language yes/no, option synonyms, limits,
and privacy (identity numbers are never stored).
"""

import difflib
import re
import unicodedata
from datetime import date, datetime
from typing import Any

from voice_engine.domain.forms.template import FieldType, FormField

_INDIC_DIGITS = {
    **{ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")},  # Devanagari
    **{ord(c): str(i) for i, c in enumerate("౦౧౨౩౪౫౬౭౮౯")},  # Telugu
    **{ord(c): str(i) for i, c in enumerate("௦௧௨௩௪௫௬௭௮௯")},  # Tamil
    **{ord(c): str(i) for i, c in enumerate("೦೧೨೩೪೫೬೭೮೯")},  # Kannada
    **{ord(c): str(i) for i, c in enumerate("൦൧൨൩൪൫൬൭൮൯")},  # Malayalam
    **{ord(c): str(i) for i, c in enumerate("০১২৩৪৫৬৭৮৯")},  # Bengali
    **{ord(c): str(i) for i, c in enumerate("૦૧૨૩૪૫૬૭૮૯")},  # Gujarati
    **{ord(c): str(i) for i, c in enumerate("੦੧੨੩੪੫੬੭੮੯")},  # Gurmukhi
}

_MULTIPLIERS = {
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "लाख": 100_000,
    "లక్ష": 100_000,
    "లక్షలు": 100_000,
    "லட்சம்": 100_000,
    "ಲಕ್ಷ": 100_000,
    "ലക്ഷം": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "करोड़": 10_000_000,
    "కోటి": 10_000_000,
    "కోట్లు": 10_000_000,
    "thousand": 1_000,
    "हज़ार": 1_000,
    "हजार": 1_000,
    "వేలు": 1_000,
    "వెయ్యి": 1_000,
}

_EN_SMALL = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_EN_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

_TRUE_WORDS = {
    "true",
    "yes",
    "y",
    "yeah",
    "haan",
    "ha",
    "han",
    "हाँ",
    "हां",
    "है",
    "हैं",
    "అవును",
    "ఉంది",
    "ఉన్నాయి",
    "ఉన్నది",
    "ஆம்",
    "உண்டு",
    "ಹೌದು",
    "ಇದೆ",
    "അതെ",
    "ഉണ്ട്",
    "1",
}
_FALSE_WORDS = {
    "false",
    "no",
    "n",
    "nahi",
    "nahin",
    "नहीं",
    "नही",
    "लेदु",
    "లేదు",
    "లేవు",
    "కాదు",
    "இல்லை",
    "ಇಲ್ಲ",
    "ഇല്ല",
    "0",
}

_UNIT_ALIASES = {
    "in": "in",
    "inch": "in",
    "inches": "in",
    '"': "in",
    "ఇంచ్": "in",
    "ఇంచులు": "in",
    "इंच": "in",
    "cm": "cm",
    "cms": "cm",
    "centimeter": "cm",
    "centimetre": "cm",
    "సెం.మీ": "cm",
    "सेमी": "cm",
    "m": "m",
    "meter": "m",
    "metre": "m",
    "kg": "kg",
    "g": "g",
}
_TO_CM = {"in": 2.54, "cm": 1.0, "m": 100.0}

_LONG_DIGITS = re.compile(r"\d[\d\s\-]{5,}\d")


class NormalizationError(ValueError):
    """The value cannot be stored in this field."""


def strip_punctuation(text: str) -> str:
    """Drop punctuation and symbols but keep letters, digits, and Indic vowel signs (marks)."""
    return "".join(
        " " if unicodedata.category(ch)[0] in "PSZ" else ch
        for ch in text
        if ch not in "\u200c\u200d"
    )


def fold(text: str) -> str:
    """Case-, punctuation-, and whitespace-insensitive comparison key (script-safe)."""
    text = strip_punctuation(unicodedata.normalize("NFKC", text).casefold())
    return re.sub(r"\s+", " ", text).strip()


_TRUE_FOLDED: frozenset[str] = frozenset()
_FALSE_FOLDED: frozenset[str] = frozenset()


def to_ascii_digits(text: str) -> str:
    return text.translate(_INDIC_DIGITS)


def redact_ids(text: str | None) -> str | None:
    """Remove long digit runs (Aadhaar, phone, account numbers) from evidence text."""
    if text is None:
        return None
    return _LONG_DIGITS.sub("[number removed]", to_ascii_digits(text))


def _english_words_to_number(text: str) -> float | None:
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return None
    total, seen = 0, False
    for word in words:
        if word in _EN_SMALL:
            total += _EN_SMALL[word]
            seen = True
        elif word in _EN_TENS:
            total += _EN_TENS[word]
            seen = True
        elif word in {"and", "a"}:
            continue
        elif word == "hundred" and seen:
            total *= 100
        else:
            return None
    return float(total) if seen else None


def parse_number(raw: Any) -> float:
    """Parse "23", "౨౩", "2.5", "2 lakh", "1,50,000", "twenty three" into a number."""
    if isinstance(raw, bool):
        raise NormalizationError("Expected a number.")
    if isinstance(raw, int | float):
        return float(raw)
    text = to_ascii_digits(str(raw)).strip().lower().replace(",", "")
    if not text:
        raise NormalizationError("Expected a number.")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if match:
        number = float(match.group())
        rest = text[match.end() :].strip()
        for word, factor in _MULTIPLIERS.items():
            if rest.startswith(word):
                number *= factor
                break
        if "and a half" in rest or "half" == rest:
            number += 0.5
        return number
    words = _english_words_to_number(text)
    if words is not None:
        return words
    raise NormalizationError(f"'{raw}' is not a number.")


def _match_option(field: FormField, raw: str) -> str:
    target = fold(raw)
    if not target:
        raise NormalizationError("Empty choice.")
    for opt in field.options:
        candidates = [opt.code, *opt.labels.values(), *opt.synonyms]
        if any(fold(c) == target for c in candidates):
            return opt.code
    # Close spelling of a label or synonym (speech recognition variants).
    best_code, best_score = None, 0.0
    for opt in field.options:
        for cand in [*opt.labels.values(), *opt.synonyms]:
            score = difflib.SequenceMatcher(None, fold(cand), target).ratio()
            if score > best_score:
                best_code, best_score = opt.code, score
    if best_code and best_score >= 0.86:
        return best_code
    raise NormalizationError(f"'{raw}' is not one of the allowed choices.")


def _parse_date(raw: str, today: date) -> str:
    text = to_ascii_digits(raw).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise NormalizationError(f"'{raw}' is not a date (expected YYYY-MM-DD).")


def _check_range(field: FormField, number: float) -> None:
    if field.min is not None and number < field.min:
        raise NormalizationError(f"{number:g} is below the allowed minimum {field.min:g}.")
    if field.max is not None and number > field.max:
        raise NormalizationError(f"{number:g} is above the allowed maximum {field.max:g}.")


def normalize_value(field: FormField, raw: Any, *, today: date) -> Any:
    """Coerce `raw` to the field type or raise NormalizationError with a plain reason."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise NormalizationError("Empty value.")

    if field.type == FieldType.BOOLEAN:
        if isinstance(raw, bool):
            return raw
        key = fold(str(raw))
        if key in _TRUE_FOLDED:
            return True
        if key in _FALSE_FOLDED:
            return False
        raise NormalizationError(f"'{raw}' is not yes or no.")

    if field.type in (FieldType.INTEGER, FieldType.DECIMAL):
        number = parse_number(raw)
        _check_range(field, number)
        if field.type == FieldType.INTEGER:
            if abs(number - round(number)) > 1e-9:
                raise NormalizationError(f"{number:g} is not a whole number.")
            return int(round(number))
        return round(number, 3)

    if field.type == FieldType.MEASUREMENT:
        text = to_ascii_digits(str(raw)).strip().lower()
        number = parse_number(text)
        unit_word = re.sub(r"[-\d.,\s]+", " ", text).strip().split(" ")[0] if text else ""
        unit = _UNIT_ALIASES.get(unit_word, field.unit)
        target = field.unit or unit
        if unit in _TO_CM and target in _TO_CM and unit != target:
            number = number * _TO_CM[unit] / _TO_CM[target]
        _check_range(field, number)
        return round(number, 2)

    if field.type == FieldType.SELECT:
        return _match_option(field, str(raw))

    if field.type == FieldType.MULTISELECT:
        pieces = raw if isinstance(raw, list) else re.split(r",|;|\band\b|మరియు|और", str(raw))
        codes: list[str] = []
        for piece in pieces:
            if str(piece).strip():
                code = _match_option(field, str(piece))
                if code not in codes:
                    codes.append(code)
        if not codes:
            raise NormalizationError("No valid choices.")
        return codes

    if field.type == FieldType.DATE:
        return _parse_date(str(raw), today)

    if field.type == FieldType.PHONE:
        digits = re.sub(r"\D", "", to_ascii_digits(str(raw)))
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        if len(digits) != 10:
            raise NormalizationError("A phone number needs 10 digits.")
        return digits

    text = re.sub(r"\s+", " ", str(raw)).strip()
    if field.sensitive and _LONG_DIGITS.search(to_ascii_digits(text)):
        raise NormalizationError("Identity numbers are not stored.")
    if len(text) > 200:
        raise NormalizationError("Text is too long.")
    return text


_TRUE_FOLDED = frozenset(fold(w) for w in _TRUE_WORDS)
_FALSE_FOLDED = frozenset(fold(w) for w in _FALSE_WORDS)
