"""Typed clarification domain contracts, validation, and JSON serialization."""

import json
import re
from dataclasses import dataclass
from enum import StrEnum

from voice_engine.domain.processing.exceptions import ClarificationValidationError

_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACE_RE = re.compile(r"\s+")
MAX_CLARIFICATION_ANSWER_LEN = 500


class ClarificationReason(StrEnum):
    """Canonical ambiguity reasons causing execution to pause for clarification."""

    AMBIGUOUS_EXISTING_ITEM = "ambiguous_existing_item"
    DUPLICATE_CANDIDATE = "duplicate_candidate"
    AMBIGUOUS_UNIT_OR_QUANTITY = "ambiguous_unit_or_quantity"
    AMBIGUOUS_CATEGORY = "ambiguous_category"
    MISSING_ACTION_TARGET = "missing_action_target"
    UNCLEAR_TRANSCRIPT_PHRASE = "unclear_transcript_phrase"


@dataclass(frozen=True)
class ClarificationOption:
    """Typed selectable option referencing grounded entity identifiers (zero Any types)."""

    option_id: str
    label: str
    description: str | None = None
    target_item_id: str | None = None
    target_category_id: str | None = None

    def __post_init__(self) -> None:
        if not self.option_id.strip():
            raise ClarificationValidationError("Clarification option_id must not be empty.")
        if not self.label.strip():
            raise ClarificationValidationError("Clarification option label must not be empty.")


@dataclass(frozen=True)
class ClarificationQuestion:
    """Typed ambiguity prompt paused on an AWAITING_CLARIFICATION run."""

    question_id: str
    reason: ClarificationReason
    prompt: str
    target_phrase: str | None = None
    allow_custom_answer: bool = True
    options: tuple[ClarificationOption, ...] = ()

    def __post_init__(self) -> None:
        if not self.question_id.strip():
            raise ClarificationValidationError("Clarification question_id must not be empty.")
        if not self.prompt.strip():
            raise ClarificationValidationError("Clarification question prompt must not be empty.")
        opt_ids = [opt.option_id for opt in self.options]
        if len(set(opt_ids)) != len(opt_ids):
            raise ClarificationValidationError(
                f"Duplicate option_id in clarification question '{self.question_id}'."
            )


@dataclass(frozen=True)
class ClarificationAnswer:
    """Sanitized user answer targeting one pending ClarificationQuestion."""

    question_id: str
    selected_option_id: str | None = None
    answer_text: str | None = None


@dataclass(frozen=True)
class ClarificationRoundRecord:
    """Immutable audit record of questions asked and accepted answers for one round."""

    round_number: int
    questions: tuple[ClarificationQuestion, ...]
    answers: tuple[ClarificationAnswer, ...]

    def __post_init__(self) -> None:
        if self.round_number < 1:
            raise ClarificationValidationError("Clarification round_number must be >= 1.")


def sanitize_clarification_text(raw: str | None) -> str | None:
    """Strip control characters, normalize whitespace, and enforce bounded custom text length."""
    if raw is None:
        return None
    cleaned = _CTRL_CHARS_RE.sub("", raw)
    cleaned = _SPACE_RE.sub(" ", cleaned).strip()
    if not cleaned:
        return None
    if len(cleaned) > MAX_CLARIFICATION_ANSWER_LEN:
        raise ClarificationValidationError(
            f"Clarification custom answer must not exceed {MAX_CLARIFICATION_ANSWER_LEN} "
            "characters."
        )
    return cleaned


def validate_clarification_answers(
    *,
    pending_questions: tuple[ClarificationQuestion, ...],
    submitted_answers: tuple[ClarificationAnswer, ...],
) -> tuple[ClarificationAnswer, ...]:
    """Validate that answers cover every pending question once and satisfy option rules."""
    if not pending_questions:
        raise ClarificationValidationError("Processing run has no pending clarification questions.")
    if not submitted_answers:
        raise ClarificationValidationError("At least one clarification answer must be submitted.")

    questions_by_id = {q.question_id: q for q in pending_questions}
    seen_q_ids: set[str] = set()
    normalized: dict[str, ClarificationAnswer] = {}

    for ans in submitted_answers:
        qid = ans.question_id.strip()
        if qid not in questions_by_id:
            raise ClarificationValidationError(
                f"Clarification answer references unknown question_id '{ans.question_id}'."
            )
        if qid in seen_q_ids:
            raise ClarificationValidationError(
                f"Duplicate clarification answer submitted for question_id '{qid}'."
            )
        seen_q_ids.add(qid)

        question = questions_by_id[qid]
        opt_id = ans.selected_option_id.strip() if isinstance(ans.selected_option_id, str) else None
        if opt_id == "":
            opt_id = None
        custom_text = sanitize_clarification_text(ans.answer_text)

        if opt_id is None and custom_text is None:
            raise ClarificationValidationError(
                f"Question '{qid}' requires either selected_option_id or non-empty answer_text."
            )
        if opt_id is not None:
            valid_opt_ids = {opt.option_id for opt in question.options}
            if opt_id not in valid_opt_ids:
                raise ClarificationValidationError(
                    f"Option '{opt_id}' is not valid for question '{qid}'."
                )
        if custom_text is not None and not question.allow_custom_answer:
            raise ClarificationValidationError(
                f"Custom text answers are not permitted for question '{qid}'."
            )

        normalized[qid] = ClarificationAnswer(
            question_id=qid,
            selected_option_id=opt_id,
            answer_text=custom_text,
        )

    missing = [q.question_id for q in pending_questions if q.question_id not in seen_q_ids]
    if missing:
        raise ClarificationValidationError(
            f"Missing answer(s) for clarification question(s): {', '.join(missing)}."
        )

    return tuple(normalized[q.question_id] for q in pending_questions)


def _question_to_dict(q: ClarificationQuestion) -> dict[str, object]:
    return {
        "question_id": q.question_id,
        "reason": q.reason.value,
        "prompt": q.prompt,
        "target_phrase": q.target_phrase,
        "allow_custom_answer": q.allow_custom_answer,
        "options": [
            {
                "option_id": opt.option_id,
                "label": opt.label,
                "description": opt.description,
                "target_item_id": opt.target_item_id,
                "target_category_id": opt.target_category_id,
            }
            for opt in q.options
        ],
    }


def _dict_to_question(raw: dict[str, object]) -> ClarificationQuestion:
    raw_opts = raw.get("options")
    opts_list: list[ClarificationOption] = []
    if isinstance(raw_opts, list):
        for item in raw_opts:
            if not isinstance(item, dict):
                continue
            desc = item.get("description")
            t_item = item.get("target_item_id")
            t_cat = item.get("target_category_id")
            opts_list.append(
                ClarificationOption(
                    option_id=str(item["option_id"]),
                    label=str(item["label"]),
                    description=str(desc) if desc is not None else None,
                    target_item_id=str(t_item) if t_item is not None else None,
                    target_category_id=str(t_cat) if t_cat is not None else None,
                )
            )
    target_phrase = raw.get("target_phrase")
    return ClarificationQuestion(
        question_id=str(raw["question_id"]),
        reason=ClarificationReason(str(raw["reason"])),
        prompt=str(raw["prompt"]),
        target_phrase=str(target_phrase) if target_phrase is not None else None,
        allow_custom_answer=bool(raw.get("allow_custom_answer", True)),
        options=tuple(opts_list),
    )


def _answer_to_dict(ans: ClarificationAnswer) -> dict[str, object]:
    return {
        "question_id": ans.question_id,
        "selected_option_id": ans.selected_option_id,
        "answer_text": ans.answer_text,
    }


def _dict_to_answer(raw: dict[str, object]) -> ClarificationAnswer:
    opt_id = raw.get("selected_option_id")
    text = raw.get("answer_text")
    return ClarificationAnswer(
        question_id=str(raw["question_id"]),
        selected_option_id=str(opt_id) if opt_id is not None else None,
        answer_text=str(text) if text is not None else None,
    )


def serialize_clarification_questions(questions: tuple[ClarificationQuestion, ...]) -> str:
    """Serialize ClarificationQuestion tuple into JSON string."""
    return json.dumps([_question_to_dict(q) for q in questions], ensure_ascii=False)


def deserialize_clarification_questions(raw_json: str) -> tuple[ClarificationQuestion, ...]:
    """Reconstruct ClarificationQuestion tuple from stored JSON."""
    parsed = json.loads(raw_json)
    if not isinstance(parsed, list):
        raise ClarificationValidationError("Stored pending clarifications JSON must be a list.")
    return tuple(_dict_to_question(item) for item in parsed if isinstance(item, dict))


def serialize_clarification_history(history: tuple[ClarificationRoundRecord, ...]) -> str:
    """Serialize immutable clarification history rounds to JSON string."""
    payload = [
        {
            "round_number": rec.round_number,
            "questions": [_question_to_dict(q) for q in rec.questions],
            "answers": [_answer_to_dict(a) for a in rec.answers],
        }
        for rec in history
    ]
    return json.dumps(payload, ensure_ascii=False)


def deserialize_clarification_history(raw_json: str) -> tuple[ClarificationRoundRecord, ...]:
    """Reconstruct ClarificationRoundRecord tuple from stored JSON."""
    parsed = json.loads(raw_json)
    if not isinstance(parsed, list):
        raise ClarificationValidationError("Stored clarification history JSON must be a list.")
    rounds: list[ClarificationRoundRecord] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        raw_qs = item.get("questions")
        raw_as = item.get("answers")
        qs = (
            tuple(_dict_to_question(q) for q in raw_qs if isinstance(q, dict))
            if isinstance(raw_qs, list)
            else ()
        )
        ans = (
            tuple(_dict_to_answer(a) for a in raw_as if isinstance(a, dict))
            if isinstance(raw_as, list)
            else ()
        )
        raw_round = item.get("round_number", 0)
        round_num = int(raw_round) if isinstance(raw_round, int | str) else 0
        rounds.append(ClarificationRoundRecord(round_number=round_num, questions=qs, answers=ans))
    return tuple(rounds)
