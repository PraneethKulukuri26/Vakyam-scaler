"""Persistence and AI ports for the forms application service."""

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class StoredSubmission:
    id: str
    user_id: str
    workspace_id: str
    template_key: str
    template_version: int
    title: str
    status: str
    data: dict[str, Any]
    revision: int
    completion_pct: int
    issue_count: int
    skipped: tuple[str, ...]
    created_at: str
    updated_at: str
    submitted_at: str | None


@dataclass(frozen=True)
class FillRunRecord:
    id: str
    submission_id: str
    user_id: str
    idempotency_key: str
    input_kind: str  # "voice" | "text"
    recording_id: str | None
    transcript: str
    status: str  # "applied" | "no_op" | "clarify" | "failed"
    summary: str
    operations: list[dict[str, Any]]
    rejected: list[dict[str, Any]]
    questions: list[dict[str, Any]]
    error_code: str | None
    error_message: str | None
    llm_model: str | None
    llm_latency_ms: int | None
    revision_after: int | None
    created_at: str


@dataclass(frozen=True)
class FieldIndexRow:
    path: str
    item_id: str | None
    field_key: str
    value_text: str | None
    value_num: float | None
    state: str
    source_quote: str | None
    confidence: float | None
    manual: bool
    updated_at: str


@dataclass(frozen=True)
class SubmissionChange:
    """Everything committed atomically when a submission's data changes."""

    data: dict[str, Any]
    completion_pct: int
    issue_count: int
    actor: str  # "voice" | "manual" | "system"
    summary: str
    operations: list[dict[str, Any]]
    field_rows: list[FieldIndexRow] = field(default_factory=list)
    status: str | None = None
    submitted_at: str | None = None


class FormRepository(Protocol):
    def create_submission(
        self, submission: StoredSubmission, field_rows: list[FieldIndexRow]
    ) -> StoredSubmission: ...

    def get_submission(self, *, submission_id: str, user_id: str) -> StoredSubmission | None: ...

    def list_submissions(self, *, workspace_id: str, user_id: str) -> list[StoredSubmission]: ...

    def commit_change(
        self,
        *,
        submission_id: str,
        user_id: str,
        expected_revision: int,
        change: SubmissionChange,
        run: FillRunRecord | None,
        now_iso: str,
    ) -> StoredSubmission: ...

    def record_run(self, run: FillRunRecord) -> None: ...

    def find_run(self, *, submission_id: str, idempotency_key: str) -> FillRunRecord | None: ...

    def latest_runs(self, *, submission_id: str, limit: int = 5) -> list[FillRunRecord]: ...

    def revision_snapshot(
        self, *, submission_id: str, revision_number: int
    ) -> dict[str, Any] | None: ...

    def update_skipped(
        self, *, submission_id: str, user_id: str, skipped: tuple[str, ...]
    ) -> None: ...

    def delete_submission(self, *, submission_id: str, user_id: str) -> list[str]: ...


@dataclass(frozen=True)
class FormFillRequest:
    """Context handed to the AI form filler."""

    template_catalog: list[dict[str, Any]]
    current_state: list[dict[str, Any]]
    transcript: str
    language: str | None
    today_iso: str
    answering_question: str | None = None


@dataclass(frozen=True)
class FormFillProposal:
    outcome: str  # "apply" | "no_op" | "clarify"
    summary: str
    operations: list[dict[str, Any]]
    questions: list[dict[str, Any]]
    llm_model: str | None = None
    llm_latency_ms: int | None = None


class FormFiller(Protocol):
    @property
    def is_configured(self) -> bool: ...

    async def propose(self, request: FormFillRequest) -> FormFillProposal: ...


@dataclass(frozen=True)
class StoredTemplate:
    """A form in the user's library (from a photo/PDF, XLSForm, or a spoken description).

    ``workspace_id`` only records where it was made; library forms work in every workspace.
    """

    key: str
    version: int
    user_id: str
    workspace_id: str | None
    status: str  # "draft" | "published"
    source: str  # "document" | "xlsform" | "voice" | "manual"
    source_filename: str | None
    definition: dict[str, Any]
    notes: tuple[str, ...]
    created_at: str
    updated_at: str
    published_at: str | None


class FormTemplateRepository(Protocol):
    def save(self, template: StoredTemplate) -> StoredTemplate: ...

    def get(
        self, *, key: str, user_id: str, version: int | None = None
    ) -> StoredTemplate | None: ...

    def list_for_user(self, *, user_id: str) -> list[StoredTemplate]: ...

    def submission_counts(self, *, user_id: str) -> dict[str, int]: ...

    def delete(self, *, key: str, user_id: str) -> None: ...

    def submission_count(self, *, key: str, user_id: str) -> int: ...


@dataclass(frozen=True)
class ExtractedForm:
    """What a document reader returns: a raw template dict or a reason it is not a form."""

    definition: dict[str, Any] | None
    not_a_form_reason: str | None = None
    notes: tuple[str, ...] = ()


class DocumentFormReader(Protocol):
    @property
    def is_configured(self) -> bool: ...

    async def read(self, *, data: bytes, mime_type: str, language: str | None) -> ExtractedForm: ...


class FormDesigner(Protocol):
    """Designs a form from a spoken or typed description of the questions to ask."""

    @property
    def is_configured(self) -> bool: ...

    async def design(self, *, description: str, language: str | None) -> ExtractedForm: ...


class XLSFormConverter(Protocol):
    def convert(self, data: bytes) -> tuple[dict[str, Any], list[str]]: ...
