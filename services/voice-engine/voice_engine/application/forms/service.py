"""Form submissions: create, fill by voice/text, edit, skip, undo, submit, delete, export."""

import asyncio
import csv
import io
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from voice_engine.application.auth.dto import StoredUser
from voice_engine.application.auth.ports import UserAuthRepository
from voice_engine.application.forms.ports import (
    FieldIndexRow,
    FillRunRecord,
    FormFiller,
    FormFillRequest,
    FormRepository,
    StoredSubmission,
    StoredTemplate,
    SubmissionChange,
)
from voice_engine.application.forms.templates import TemplateCatalog
from voice_engine.application.processing.dto import select_succeeded_attempt
from voice_engine.application.recordings.service import RecordingService
from voice_engine.core.errors import ApplicationError, RequestTimeoutError, ScalarBaseError
from voice_engine.domain.forms.context import current_state, template_catalog
from voice_engine.domain.forms.exceptions import (
    FormRevisionConflictError,
    FormStateConflictError,
    FormSubmissionNotFoundError,
    FormSubmitBlockedError,
)
from voice_engine.domain.forms.operations import (
    Actor,
    ApplyResult,
    FormOp,
    OpType,
    apply_operations,
)
from voice_engine.domain.forms.rules import (
    Completion,
    Issue,
    Question,
    completion,
    compute_issues,
    plan_questions,
)
from voice_engine.domain.forms.submission import (
    display_value,
    empty_data,
    iter_items,
    iter_values,
    value_state,
)
from voice_engine.domain.forms.template import FormTemplate, label_for
from voice_engine.domain.recordings.exceptions import RecordingNotFoundError
from voice_engine.use_cases.llm_exceptions import LLMUnavailableError

logger = logging.getLogger(__name__)


class FormIntelligenceUnavailableError(LLMUnavailableError):
    """No AI provider is configured (missing GEMINI_API_KEY); maps to HTTP 503."""

    def __init__(self) -> None:
        super().__init__(
            "Form intelligence is not configured on the server (missing GEMINI_API_KEY)."
        )
        self.error_code = "INTELLIGENCE_NOT_CONFIGURED"


IST = timezone(timedelta(hours=5, minutes=30))
_MAX_TEXT_INPUT = 2000


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _today() -> date:
    return datetime.now(IST).date()


@dataclass(frozen=True)
class FormView:
    submission: StoredSubmission
    template: FormTemplate
    language: str | None
    issues: list[Issue]
    questions: list[Question]
    completion: Completion
    last_run: FillRunRecord | None = None
    ai_questions: list[dict[str, Any]] = field(default_factory=list)


def _op_from_dict(raw: dict[str, Any]) -> FormOp:
    op_type = OpType(str(raw.get("op_type")))
    except_items = raw.get("except_items") or ()
    confidence = raw.get("confidence")
    return FormOp(
        op_type=op_type,
        path=raw.get("path") or None,
        group_path=raw.get("group_path") or None,
        client_ref=raw.get("client_ref") or None,
        item_path=raw.get("item_path") or None,
        field=raw.get("field") or None,
        value=raw.get("value"),
        state=raw.get("state") or None,
        quote=raw.get("source_quote") or raw.get("quote") or None,
        confidence=float(confidence) if isinstance(confidence, int | float) else None,
        inferred=bool(raw.get("inferred")),
        correction=bool(raw.get("correction")),
        approximate=bool(raw.get("approximate")),
        except_items=tuple(str(x) for x in except_items),
    )


def _parse_ops(raw_ops: list[dict[str, Any]]) -> tuple[list[FormOp], list[dict[str, Any]]]:
    ops: list[FormOp] = []
    rejected: list[dict[str, Any]] = []
    for raw in raw_ops:
        try:
            ops.append(_op_from_dict(raw))
        except (ValueError, TypeError):
            rejected.append({"operation": raw, "reason": "Unknown operation type."})
    return ops, rejected


def _op_to_dict(op: FormOp) -> dict[str, Any]:
    out: dict[str, Any] = {"op_type": op.op_type.value}
    for key in ("path", "group_path", "client_ref", "item_path", "field", "state", "quote"):
        value = getattr(op, key)
        if value:
            out[key] = value
    if op.value is not None:
        out["value"] = op.value
    for flag in ("inferred", "correction", "approximate"):
        if getattr(op, flag):
            out[flag] = True
    if op.except_items:
        out["except_items"] = list(op.except_items)
    return out


class FormService:
    def __init__(
        self,
        *,
        repository: FormRepository,
        auth_repository: UserAuthRepository,
        recording_service: RecordingService,
        filler: FormFiller,
        catalog: TemplateCatalog,
        fill_timeout_seconds: float = 50.0,
    ) -> None:
        self._repo = repository
        self._auth = auth_repository
        self._recordings = recording_service
        self._filler = filler
        self._catalog = catalog
        self._fill_timeout = fill_timeout_seconds

    # ------------------------------------------------------------ helpers

    @staticmethod
    def _language(user: StoredUser) -> str | None:
        return user.dictionary.primary_language if user.dictionary else None

    def _require_workspace(self, workspace_id: str, user: StoredUser) -> None:
        if (
            self._auth.get_workspace_for_user(workspace_id=workspace_id.strip(), user_id=user.id)
            is None
        ):
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )

    def _load(self, submission_id: str, user: StoredUser) -> tuple[StoredSubmission, FormTemplate]:
        sub = self._repo.get_submission(submission_id=submission_id.strip(), user_id=user.id)
        if sub is None:
            raise FormSubmissionNotFoundError()
        return sub, self._catalog.get(
            sub.template_key, sub.template_version, user_id=user.id, allow_draft=True
        )

    @staticmethod
    def _require_draft(sub: StoredSubmission) -> None:
        if sub.status == "submitted":
            raise FormStateConflictError(
                "This form was already submitted and can no longer be changed.",
                error_code="FORM_ALREADY_SUBMITTED",
            )

    @staticmethod
    def _field_rows(template: FormTemplate, data: dict[str, Any]) -> list[FieldIndexRow]:
        rows: list[FieldIndexRow] = []
        for ref in iter_values(template, data):
            entry = ref.entry
            if not entry:
                continue
            value = entry.get("value")
            rows.append(
                FieldIndexRow(
                    path=ref.path,
                    item_id=ref.item_id,
                    field_key=ref.field.key,
                    value_text=json.dumps(value, ensure_ascii=False)
                    if isinstance(value, list)
                    else (None if value is None else str(value)),
                    value_num=float(value)
                    if isinstance(value, int | float) and not isinstance(value, bool)
                    else None,
                    state=str(entry.get("state")),
                    source_quote=entry.get("quote"),
                    confidence=entry.get("confidence"),
                    manual=bool(entry.get("manual")),
                    updated_at=str(entry.get("updated_at") or _now_iso()),
                )
            )
        return rows

    def _view(
        self,
        sub: StoredSubmission,
        template: FormTemplate,
        user: StoredUser,
        *,
        last_run: FillRunRecord | None = None,
        include_runs: bool = True,
    ) -> FormView:
        language = self._language(user)
        issues = compute_issues(template, sub.data, language)
        questions = plan_questions(
            template, sub.data, issues, language, skipped=frozenset(sub.skipped)
        )
        run = last_run
        if run is None and include_runs:
            runs = self._repo.latest_runs(submission_id=sub.id, limit=1)
            run = runs[0] if runs else None
        ai_questions = run.questions if run is not None and run.status == "clarify" else []
        return FormView(
            submission=sub,
            template=template,
            language=language,
            issues=issues,
            questions=questions,
            completion=completion(template, sub.data),
            last_run=run,
            ai_questions=ai_questions,
        )

    def _change(
        self,
        template: FormTemplate,
        data: dict[str, Any],
        *,
        actor: str,
        summary: str,
        operations: list[dict[str, Any]],
        status: str | None = None,
        submitted_at: str | None = None,
    ) -> SubmissionChange:
        issues = compute_issues(template, data, None)
        return SubmissionChange(
            data=data,
            completion_pct=completion(template, data).percent,
            issue_count=len(issues),
            actor=actor,
            summary=summary,
            operations=operations,
            field_rows=self._field_rows(template, data),
            status=status,
            submitted_at=submitted_at,
        )

    # ------------------------------------------------------------ queries

    def list_templates(
        self, *, user: StoredUser | None = None, workspace_id: str | None = None
    ) -> list[tuple[FormTemplate, StoredTemplate | None]]:
        """Built-in templates plus this workspace's published ones."""
        out: list[tuple[FormTemplate, StoredTemplate | None]] = [
            (t, None) for t in self._catalog.builtin()
        ]
        if user is not None and workspace_id:
            self._require_workspace(workspace_id, user)
            out.extend(self._catalog.published_for(user_id=user.id))
        return out

    def list_submissions(
        self, *, user: StoredUser, workspace_id: str
    ) -> list[tuple[StoredSubmission, FormTemplate]]:
        self._require_workspace(workspace_id, user)
        out = []
        for sub in self._repo.list_submissions(workspace_id=workspace_id.strip(), user_id=user.id):
            try:
                template = self._catalog.get(
                    sub.template_key, sub.template_version, user_id=user.id, allow_draft=True
                )
                out.append((sub, template))
            except ScalarBaseError:
                logger.warning("form_template_missing key=%s", sub.template_key)
        return out

    def get_view(self, *, user: StoredUser, submission_id: str) -> FormView:
        sub, template = self._load(submission_id, user)
        return self._view(sub, template, user)

    # ------------------------------------------------------------ commands

    def create_submission(
        self, *, user: StoredUser, workspace_id: str, template_key: str, title: str | None = None
    ) -> FormView:
        self._require_workspace(workspace_id, user)
        template = self._catalog.get(template_key.strip(), user_id=user.id)
        now = _now_iso()
        language = self._language(user)
        default_title = f"{label_for(template.titles, language)} · {_today().strftime('%d %b')}"
        cleaned_title = (title or "").strip()[:120] or default_title
        data = empty_data(template)
        issues = compute_issues(template, data, None)
        sub = StoredSubmission(
            id=f"frm_{uuid4().hex[:20]}",
            user_id=user.id,
            workspace_id=workspace_id.strip(),
            template_key=template.key,
            template_version=template.version,
            title=cleaned_title,
            status="draft",
            data=data,
            revision=1,
            completion_pct=completion(template, data).percent,
            issue_count=len(issues),
            skipped=(),
            created_at=now,
            updated_at=now,
            submitted_at=None,
        )
        created = self._repo.create_submission(sub, [])
        return self._view(created, template, user, include_runs=False)

    async def fill(
        self,
        *,
        user: StoredUser,
        submission_id: str,
        idempotency_key: str,
        recording_id: str | None = None,
        transcription_attempt_id: str | None = None,
        text: str | None = None,
        answering_issue_id: str | None = None,
    ) -> FormView:
        key = idempotency_key.strip()
        if not key or len(key) > 128:
            raise ApplicationError(
                "idempotency_key must be 1-128 characters.",
                error_code="INVALID_IDEMPOTENCY_KEY",
                status_code=422,
            )
        sub, template = self._load(submission_id, user)
        replay = self._repo.find_run(submission_id=sub.id, idempotency_key=key)
        if replay is not None:
            return self._view(sub, template, user, last_run=replay)
        self._require_draft(sub)

        transcript, input_kind, rec_id = self._resolve_input(
            sub, user, recording_id=recording_id, attempt_id=transcription_attempt_id, text=text
        )
        if not self._filler.is_configured:
            raise FormIntelligenceUnavailableError()

        language = self._language(user)
        answering = None
        if answering_issue_id:
            for issue in compute_issues(template, sub.data, language):
                if issue.id == answering_issue_id:
                    answering = issue.message

        def base_run(status: str, **kwargs: Any) -> FillRunRecord:
            return FillRunRecord(
                id=f"frun_{uuid4().hex[:20]}",
                submission_id=sub.id,
                user_id=user.id,
                idempotency_key=key,
                input_kind=input_kind,
                recording_id=rec_id,
                transcript=transcript,
                status=status,
                summary=kwargs.get("summary", ""),
                operations=kwargs.get("operations", []),
                rejected=kwargs.get("rejected", []),
                questions=kwargs.get("questions", []),
                error_code=kwargs.get("error_code"),
                error_message=kwargs.get("error_message"),
                llm_model=kwargs.get("llm_model"),
                llm_latency_ms=kwargs.get("llm_latency_ms"),
                revision_after=None,
                created_at=_now_iso(),
            )

        try:
            proposal = await asyncio.wait_for(
                self._filler.propose(
                    FormFillRequest(
                        template_catalog=template_catalog(template, language),
                        current_state=current_state(template, sub.data, language),
                        transcript=transcript,
                        language=language,
                        today_iso=_today().isoformat(),
                        answering_question=answering,
                    )
                ),
                timeout=self._fill_timeout,
            )
        except (TimeoutError, ScalarBaseError) as exc:
            code = getattr(exc, "error_code", "FORM_FILL_TIMEOUT")
            message = getattr(exc, "message", "Understanding the voice took too long.")
            self._repo.record_run(
                base_run("failed", error_code=str(code), error_message=str(message)[:300])
            )
            if isinstance(exc, ScalarBaseError):
                raise
            raise RequestTimeoutError(str(message), error_code=str(code)) from exc

        ops, parse_rejected = _parse_ops(proposal.operations)
        for attempt in range(2):
            result: ApplyResult = apply_operations(
                template,
                sub.data,
                ops,
                actor=Actor.VOICE,
                transcript=transcript,
                today=_today(),
                now_iso=_now_iso(),
            )
            rejected = parse_rejected + [
                {"operation": _op_to_dict(o.op), "reason": o.reason} for o in result.rejected
            ]
            applied_ops = [_op_to_dict(o.op) for o in result.outcomes if o.paths]
            status = "clarify" if proposal.questions else ("applied" if result.changed else "no_op")
            run = base_run(
                status,
                summary=proposal.summary,
                operations=applied_ops,
                rejected=rejected,
                questions=proposal.questions,
                llm_model=proposal.llm_model,
                llm_latency_ms=proposal.llm_latency_ms,
            )
            if not result.changed:
                self._repo.record_run(run)
                return self._view(sub, template, user, last_run=run)
            try:
                updated = self._repo.commit_change(
                    submission_id=sub.id,
                    user_id=user.id,
                    expected_revision=sub.revision,
                    change=self._change(
                        template,
                        result.data,
                        actor="voice",
                        summary=proposal.summary or "Voice update",
                        operations=applied_ops,
                    ),
                    run=run,
                    now_iso=_now_iso(),
                )
                return self._view(updated, template, user, last_run=run)
            except FormRevisionConflictError:
                if attempt == 1:
                    raise
                # Someone edited meanwhile: re-apply the same proposal on the fresh data.
                sub, template = self._load(submission_id, user)
        raise AssertionError("unreachable")

    def _resolve_input(
        self,
        sub: StoredSubmission,
        user: StoredUser,
        *,
        recording_id: str | None,
        attempt_id: str | None,
        text: str | None,
    ) -> tuple[str, str, str | None]:
        if text is not None and text.strip():
            cleaned = text.strip()
            if len(cleaned) > _MAX_TEXT_INPUT:
                raise ApplicationError(
                    "The answer is too long.", error_code="FORM_TEXT_TOO_LONG", status_code=422
                )
            return cleaned, "text", None
        if not recording_id:
            raise ApplicationError(
                "Send a recording or a text answer.",
                error_code="FORM_INPUT_MISSING",
                status_code=422,
            )
        detail = self._recordings.get_recording_detail(
            recording_id=recording_id.strip(), user_id=user.id
        )
        if detail.detail.recording.workspace_id != sub.workspace_id:
            raise RecordingNotFoundError()
        attempt = select_succeeded_attempt(detail.detail, requested_attempt_id=attempt_id)
        transcript = (attempt.transcript or "").strip()
        if not transcript:
            raise ApplicationError(
                "Nothing was heard in this recording.",
                error_code="EMPTY_TRANSCRIPT",
                status_code=422,
            )
        return transcript, "voice", detail.detail.recording.id

    def edit(
        self,
        *,
        user: StoredUser,
        submission_id: str,
        expected_revision: int,
        operations: list[dict[str, Any]],
        summary: str | None = None,
    ) -> FormView:
        sub, template = self._load(submission_id, user)
        self._require_draft(sub)
        ops, parse_rejected = _parse_ops(operations)
        result = apply_operations(
            template, sub.data, ops, actor=Actor.MANUAL, today=_today(), now_iso=_now_iso()
        )
        problems = parse_rejected + [o.reason for o in result.rejected if o.reason]
        if problems:
            first = problems[0]
            reason = first if isinstance(first, str) else first.get("reason", "Invalid edit.")
            raise ApplicationError(
                str(reason),
                error_code="FORM_EDIT_INVALID",
                status_code=422,
                details={"problems": [str(p) for p in problems][:5]},
            )
        if not result.changed:
            return self._view(sub, template, user)
        applied = [_op_to_dict(o.op) for o in result.outcomes if o.paths]
        updated = self._repo.commit_change(
            submission_id=sub.id,
            user_id=user.id,
            expected_revision=expected_revision,
            change=self._change(
                template,
                result.data,
                actor="manual",
                summary=summary or "Edited by hand",
                operations=applied,
            ),
            run=None,
            now_iso=_now_iso(),
        )
        return self._view(updated, template, user)

    def skip(self, *, user: StoredUser, submission_id: str, issue_id: str) -> FormView:
        sub, template = self._load(submission_id, user)
        cleaned = issue_id.strip()[:300]
        if cleaned and cleaned not in sub.skipped:
            skipped = (*sub.skipped, cleaned)[-200:]
            self._repo.update_skipped(submission_id=sub.id, user_id=user.id, skipped=skipped)
            sub, template = self._load(submission_id, user)
        return self._view(sub, template, user)

    def undo(self, *, user: StoredUser, submission_id: str, expected_revision: int) -> FormView:
        sub, template = self._load(submission_id, user)
        self._require_draft(sub)
        if sub.revision <= 1:
            raise FormStateConflictError("Nothing to undo yet.", error_code="FORM_NOTHING_TO_UNDO")
        previous = self._repo.revision_snapshot(
            submission_id=sub.id, revision_number=sub.revision - 1
        )
        if previous is None:
            raise FormStateConflictError("Nothing to undo yet.", error_code="FORM_NOTHING_TO_UNDO")
        updated = self._repo.commit_change(
            submission_id=sub.id,
            user_id=user.id,
            expected_revision=expected_revision,
            change=self._change(
                template, previous, actor="system", summary="Undid the last change", operations=[]
            ),
            run=None,
            now_iso=_now_iso(),
        )
        return self._view(updated, template, user)

    def submit(
        self, *, user: StoredUser, submission_id: str, expected_revision: int, accept_warnings: bool
    ) -> FormView:
        sub, template = self._load(submission_id, user)
        self._require_draft(sub)
        issues = compute_issues(template, sub.data, self._language(user))
        errors = [i for i in issues if i.level == "error"]
        if errors:
            raise FormSubmitBlockedError(len(errors))
        warnings = [i for i in issues if i.level == "warning"]
        if warnings and not accept_warnings:
            raise ApplicationError(
                f"{len(warnings)} answer(s) look unusual. Check them or submit anyway.",
                error_code="FORM_HAS_WARNINGS",
                status_code=422,
                details={"warning_count": len(warnings)},
            )
        now = _now_iso()
        updated = self._repo.commit_change(
            submission_id=sub.id,
            user_id=user.id,
            expected_revision=expected_revision,
            change=self._change(
                template,
                sub.data,
                actor="system",
                summary="Submitted",
                operations=[],
                status="submitted",
                submitted_at=now,
            ),
            run=None,
            now_iso=now,
        )
        return self._view(updated, template, user)

    async def delete(self, *, user: StoredUser, submission_id: str) -> None:
        recordings = self._repo.delete_submission(
            submission_id=submission_id.strip(), user_id=user.id
        )
        for recording_id in recordings:
            try:
                await self._recordings.delete_recording(recording_id=recording_id, user_id=user.id)
            except ScalarBaseError:
                logger.info("form_recording_cleanup_skipped recording_id=%s", recording_id)

    def export(self, *, user: StoredUser, submission_id: str, fmt: str) -> tuple[str, str, str]:
        sub, template = self._load(submission_id, user)
        language = self._language(user)
        safe = "".join(c if c.isalnum() else "-" for c in sub.title).strip("-") or "form"
        if fmt == "json":
            return (
                json.dumps(self._export_json(sub, template), ensure_ascii=False, indent=2),
                f"{safe}.json",
                "application/json",
            )
        if fmt != "csv":
            raise ApplicationError(
                "Export format must be csv or json.",
                error_code="FORM_EXPORT_FORMAT",
                status_code=422,
            )
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["section", "item", "field", "code", "value", "state", "evidence"])
        item_numbers = {ref.path: ref.index + 1 for ref in iter_items(template, sub.data)}
        for ref in iter_values(template, sub.data):
            if not ref.visible:
                continue
            entry = ref.entry
            item = ""
            if ref.item_path:
                number = item_numbers.get(ref.item_path, "")
                item = f"{label_for(ref.group.item_labels, language)} {number}"
            raw = entry.get("value") if entry else None
            writer.writerow(
                [
                    label_for(ref.group.labels, language),
                    item,
                    label_for(ref.field.labels, language),
                    ""
                    if raw is None
                    else (";".join(map(str, raw)) if isinstance(raw, list) else str(raw)),
                    display_value(ref.field, entry, language),
                    value_state(entry).value,
                    (entry or {}).get("quote") or "",
                ]
            )
        # UTF-8 BOM so Excel shows Telugu/Hindi correctly.
        return "﻿" + buffer.getvalue(), f"{safe}.csv", "text/csv; charset=utf-8"

    @staticmethod
    def _export_json(sub: StoredSubmission, template: FormTemplate) -> dict[str, Any]:
        def container(group: Any, node: dict[str, Any]) -> dict[str, Any]:
            out: dict[str, Any] = {}
            for fdef in group.fields:
                entry = node.get("values", {}).get(fdef.key)
                out[fdef.key] = entry.get("value") if entry else None
            for child in group.groups:
                out[child.key] = section(child, node.get("groups", {}).get(child.key, {}))
            return out

        def section(group: Any, node: dict[str, Any]) -> Any:
            if group.repeat:
                return [
                    {"id": item["id"], **container(group, item)} for item in node.get("items", [])
                ]
            return container(group, node)

        return {
            "form": template.key,
            "template_version": template.version,
            "title": sub.title,
            "status": sub.status,
            "submitted_at": sub.submitted_at,
            "data": {s.key: section(s, sub.data.get(s.key, {})) for s in template.sections},
        }
