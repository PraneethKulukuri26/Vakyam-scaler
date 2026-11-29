"""Deterministic validation: rule checks, issues, completion, and follow-up questions.

The AI never decides whether a form is valid. Rules are evaluated here, and follow-up questions
are generated from the resulting issues, so the app only asks about real gaps and contradictions.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from voice_engine.domain.forms.submission import (
    ANSWERED_STATES,
    ValueState,
    display_value,
    item_summary,
    iter_values,
    value_state,
)
from voice_engine.domain.forms.template import (
    FieldType,
    FormField,
    FormGroup,
    FormRule,
    FormTemplate,
    RuleLevel,
    label_for,
)


class IssueKind(StrEnum):
    CONFLICT = "conflict"
    RULE_ERROR = "rule_error"
    MISSING = "missing"
    MISSING_ITEMS = "missing_items"
    RULE_WARNING = "rule_warning"


_PRIORITY = {
    IssueKind.CONFLICT: 0,
    IssueKind.RULE_ERROR: 1,
    IssueKind.MISSING_ITEMS: 2,
    IssueKind.MISSING: 3,
    IssueKind.RULE_WARNING: 4,
}

_PHRASES: dict[str, dict[str, str]] = {
    "conflict": {
        "en": "{label}: I heard {a} and also {b}. Which is right?",
        "te": "{label}: {a} అని, {b} అని విన్నాను. ఏది సరైనది?",
        "hi": "{label}: मैंने {a} और {b} दोनों सुना। कौन सा सही है?",
    },
    "missing_items": {
        "en": "Tell me about each {item}.",
        "te": "ప్రతి {item} గురించి చెప్పండి.",
        "hi": "हर {item} के बारे में बताइए।",
    },
}


def _phrase(key: str, language: str | None, **kwargs: Any) -> str:
    table = _PHRASES[key]
    template = table.get(language or "", table["en"])
    return template.format(**kwargs)


@dataclass(frozen=True)
class Issue:
    id: str
    kind: IssueKind
    level: str  # "error" | "warning"
    message: str
    path: str | None = None
    paths: tuple[str, ...] = ()
    rule_id: str | None = None

    @property
    def priority(self) -> int:
        return _PRIORITY[self.kind]


@dataclass(frozen=True)
class QuestionOption:
    value: str
    label: str


@dataclass(frozen=True)
class Question:
    issue_id: str
    kind: IssueKind
    prompt: str
    path: str | None
    field_type: str | None
    options: tuple[QuestionOption, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Completion:
    answered: int
    required: int

    @property
    def percent(self) -> int:
        if self.required == 0:
            return 100
        return round(100 * self.answered / self.required)


# ---------------------------------------------------------------- helpers


def _items(data: dict[str, Any], group_key: str) -> list[dict[str, Any]]:
    node = data.get(group_key) or {}
    return list(node.get("items", []))


def _value(item: dict[str, Any], key: str) -> Any:
    entry = item.get("values", {}).get(key)
    if not entry or value_state(entry) not in ANSWERED_STATES:
        return None
    return entry.get("value")


def _top_value(data: dict[str, Any], dotted: str) -> Any:
    section, _, key = dotted.partition(".")
    entry = (data.get(section) or {}).get("values", {}).get(key)
    if not entry or value_state(entry) not in ANSWERED_STATES:
        return None
    return entry.get("value")


def _format(rule: FormRule, language: str | None, **ctx: Any) -> str:
    text = label_for(rule.messages, language)
    try:
        return text.format(**ctx)
    except (KeyError, IndexError, ValueError):
        return text


def _rule_issue(rule: FormRule, message: str, paths: tuple[str, ...], suffix: str = "") -> Issue:
    kind = IssueKind.RULE_ERROR if rule.level == RuleLevel.ERROR else IssueKind.RULE_WARNING
    return Issue(
        id=f"rule:{rule.id}{suffix}",
        kind=kind,
        level=rule.level.value,
        message=message,
        path=paths[0] if paths else None,
        paths=paths,
        rule_id=rule.id,
    )


def evaluate_rules(
    template: FormTemplate, data: dict[str, Any], language: str | None
) -> list[Issue]:
    issues: list[Issue] = []
    for rule in template.rules:
        p = rule.params
        group_key = str(p.get("group", ""))
        items = _items(data, group_key)

        if rule.type == "count_matches":
            declared = _top_value(data, str(p.get("count_path", "")))
            if declared is None or not items:
                continue
            if int(declared) != len(items):
                issues.append(
                    _rule_issue(
                        rule,
                        _format(rule, language, declared=declared, actual=len(items)),
                        (str(p.get("count_path")),),
                    )
                )

        elif rule.type == "exactly_one":
            fkey, wanted = str(p.get("field")), str(p.get("value"))
            values = [_value(item, fkey) for item in items]
            matches = [item for item, v in zip(items, values, strict=True) if v == wanted]
            if not items:
                continue
            if len(matches) > 1 or (not matches and all(v is not None for v in values)):
                paths = tuple(f"{group_key}[@{item['id']}].{fkey}" for item in (matches or items))
                issues.append(_rule_issue(rule, _format(rule, language, count=len(matches)), paths))

        elif rule.type == "younger_than":
            fkey, role = str(p.get("field")), str(p.get("role_field"))
            subjects, elders = set(p.get("subject_values", ())), set(p.get("than_values", ()))
            elder_ages = [
                _value(item, fkey)
                for item in items
                if _value(item, role) in elders and isinstance(_value(item, fkey), int | float)
            ]
            if not elder_ages:
                continue
            oldest = max(elder_ages)
            for index, item in enumerate(items):
                age = _value(item, fkey)
                if (
                    _value(item, role) in subjects
                    and isinstance(age, int | float)
                    and age >= oldest
                ):
                    issues.append(
                        _rule_issue(
                            rule,
                            _format(rule, language, age=age, elder=oldest, number=index + 1),
                            (f"{group_key}[@{item['id']}].{fkey}",),
                            suffix=f":{item['id']}",
                        )
                    )

        elif rule.type == "min_value_when":
            fkey, when = str(p.get("field")), str(p.get("when_field"))
            when_values, minimum = set(p.get("when_values", ())), p.get("min", 0)
            for index, item in enumerate(items):
                value = _value(item, fkey)
                if (
                    _value(item, when) in when_values
                    and isinstance(value, int | float)
                    and value < minimum
                ):
                    issues.append(
                        _rule_issue(
                            rule,
                            _format(rule, language, value=value, min=minimum, number=index + 1),
                            (f"{group_key}[@{item['id']}].{fkey}",),
                            suffix=f":{item['id']}",
                        )
                    )
    return issues


def _owner_label(
    template: FormTemplate,
    data: dict[str, Any],
    ref_item_path: str | None,
    group: FormGroup,
    language: str | None,
) -> str:
    if not ref_item_path:
        return ""
    for section in template.sections:
        if not section.repeat:
            continue
        for index, item in enumerate(_items(data, section.key)):
            if ref_item_path.endswith(f"[@{item['id']}]"):
                return item_summary(section, item, index, language)
    return label_for(group.item_labels, language)


def compute_issues(
    template: FormTemplate, data: dict[str, Any], language: str | None
) -> list[Issue]:
    """All current problems, most important first."""
    issues: list[Issue] = []

    for section in template.sections:
        if section.repeat and section.min_items > 0 and not _items(data, section.key):
            issues.append(
                Issue(
                    id=f"items:{section.key}",
                    kind=IssueKind.MISSING_ITEMS,
                    level="error",
                    message=_phrase(
                        "missing_items", language, item=label_for(section.item_labels, language)
                    ),
                    path=section.key,
                )
            )

    for ref in iter_values(template, data):
        if not ref.visible:
            continue
        entry = ref.entry
        state = value_state(entry)
        label = label_for(ref.field.labels, language)
        owner = _owner_label(template, data, ref.item_path, ref.group, language)
        full_label = f"{owner} · {label}" if owner else label
        if state == ValueState.CONFLICT and entry:
            alt = entry.get("alternate") or {}
            a = display_value(ref.field, entry, language)
            b = display_value(ref.field, {"value": alt.get("value")}, language)
            issues.append(
                Issue(
                    id=f"conflict:{ref.path}",
                    kind=IssueKind.CONFLICT,
                    level="error",
                    message=_phrase("conflict", language, label=full_label, a=a, b=b),
                    path=ref.path,
                )
            )
        elif ref.field.required and state == ValueState.MISSING:
            issues.append(
                Issue(
                    id=f"missing:{ref.path}",
                    kind=IssueKind.MISSING,
                    level="error",
                    message=f"{full_label}?",
                    path=ref.path,
                )
            )

    issues.extend(evaluate_rules(template, data, language))
    return sorted(issues, key=lambda issue: issue.priority)


def completion(template: FormTemplate, data: dict[str, Any]) -> Completion:
    required = answered = 0
    for ref in iter_values(template, data):
        if not ref.visible or not ref.field.required:
            continue
        required += 1
        if value_state(ref.entry) in ANSWERED_STATES:
            answered += 1
    return Completion(answered=answered, required=required)


def _field_for_path(template: FormTemplate, data: dict[str, Any], path: str) -> FormField | None:
    for ref in iter_values(template, data):
        if ref.path == path:
            return ref.field
    return None


def _options_for(field: FormField, language: str | None) -> tuple[QuestionOption, ...]:
    if field.type in (FieldType.SELECT, FieldType.MULTISELECT) and len(field.options) <= 8:
        return tuple(
            QuestionOption(value=o.code, label=label_for(o.labels, language)) for o in field.options
        )
    if field.type == FieldType.BOOLEAN:
        yes, no = (
            display_value(field, {"value": True}, language),
            display_value(field, {"value": False}, language),
        )
        return (QuestionOption(value="true", label=yes), QuestionOption(value="false", label=no))
    return ()


def plan_questions(
    template: FormTemplate,
    data: dict[str, Any],
    issues: list[Issue],
    language: str | None,
    *,
    limit: int = 2,
    skipped: frozenset[str] = frozenset(),
) -> list[Question]:
    """Next questions to ask: at most `limit`, highest priority first, never a skipped one."""
    questions: list[Question] = []
    for issue in issues:
        if issue.id in skipped or len(questions) >= limit:
            continue
        fdef = _field_for_path(template, data, issue.path) if issue.path else None
        options: tuple[QuestionOption, ...] = ()
        if issue.kind == IssueKind.CONFLICT and fdef is not None:
            entry = None
            for ref in iter_values(template, data):
                if ref.path == issue.path:
                    entry = ref.entry
            if entry:
                alt = (entry.get("alternate") or {}).get("value")
                options = (
                    QuestionOption(
                        value=_option_value(entry.get("value")),
                        label=display_value(fdef, entry, language),
                    ),
                    QuestionOption(
                        value=_option_value(alt),
                        label=display_value(fdef, {"value": alt}, language),
                    ),
                )
        elif fdef is not None and issue.kind in (
            IssueKind.MISSING,
            IssueKind.RULE_ERROR,
            IssueKind.RULE_WARNING,
        ):
            options = _options_for(fdef, language)
        questions.append(
            Question(
                issue_id=issue.id,
                kind=issue.kind,
                prompt=issue.message,
                path=issue.path if fdef is not None else None,
                field_type=fdef.type.value if fdef is not None else None,
                options=options,
            )
        )
    return questions


def _option_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)
