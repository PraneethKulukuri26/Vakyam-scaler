"""Public Pydantic schemas for Phase 3 Voice Intelligence Processing APIs."""

from typing import Any

from pydantic import BaseModel, Field

from voice_engine.adapters.inbound.http.v1.schemas.lists import PublicWorkspaceList
from voice_engine.domain.lists.operations import serialize_operation
from voice_engine.domain.processing.clarifications import (
    ClarificationAnswer,
    ClarificationOption,
    ClarificationQuestion,
    ClarificationRoundRecord,
)
from voice_engine.domain.processing.entities import ProcessingRun


class CreateListExecutionConfigPayload(BaseModel):
    """Optional configuration overrides for CREATE_LIST execution."""

    default_category_name: str = Field(default="General", min_length=1, max_length=80)
    default_list_title: str = Field(default="Voice List", min_length=1, max_length=120)
    allow_auto_rename: bool = True
    preserve_original_language: bool = True


class ExecuteUseCaseRequest(BaseModel):
    """Request payload to execute a registered voice use case on a transcribed recording."""

    recording_id: str = Field(..., min_length=1, max_length=128)
    idempotency_key: str = Field(..., min_length=1, max_length=128)
    transcription_attempt_id: str | None = Field(default=None, max_length=128)
    target_list_id: str | None = Field(default=None, max_length=128)
    retry_of_run_id: str | None = Field(default=None, max_length=128)
    config: CreateListExecutionConfigPayload | None = None


class ClarificationAnswerInput(BaseModel):
    """User answer for one pending ClarificationQuestion."""

    question_id: str = Field(..., min_length=1, max_length=128)
    selected_option_id: str | None = Field(default=None, max_length=128)
    answer_text: str | None = Field(default=None, max_length=500)


class SubmitClarificationRequest(BaseModel):
    """Request payload to submit answers for an AWAITING_CLARIFICATION run."""

    answers: list[ClarificationAnswerInput] = Field(..., min_length=1, max_length=25)
    config: CreateListExecutionConfigPayload | None = None


class PublicClarificationOption(BaseModel):
    """Selectable grounded option presented to resolve ambiguity."""

    option_id: str
    label: str
    description: str | None = None
    target_item_id: str | None = None
    target_category_id: str | None = None

    @classmethod
    def from_domain(cls, opt: ClarificationOption) -> "PublicClarificationOption":
        """Map domain ClarificationOption to public JSON schema."""
        return cls(
            option_id=opt.option_id,
            label=opt.label,
            description=opt.description,
            target_item_id=opt.target_item_id,
            target_category_id=opt.target_category_id,
        )


class PublicClarificationQuestion(BaseModel):
    """Interactive ambiguity question awaiting user choice or custom text."""

    question_id: str
    reason: str
    prompt: str
    target_phrase: str | None = None
    allow_custom_answer: bool = True
    options: list[PublicClarificationOption] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, q: ClarificationQuestion) -> "PublicClarificationQuestion":
        """Map domain ClarificationQuestion to public JSON schema."""
        return cls(
            question_id=q.question_id,
            reason=q.reason.value,
            prompt=q.prompt,
            target_phrase=q.target_phrase,
            allow_custom_answer=q.allow_custom_answer,
            options=[PublicClarificationOption.from_domain(opt) for opt in q.options],
        )


class PublicClarificationAnswer(BaseModel):
    """Recorded user response for an earlier clarification prompt."""

    question_id: str
    selected_option_id: str | None = None
    answer_text: str | None = None

    @classmethod
    def from_domain(cls, ans: ClarificationAnswer) -> "PublicClarificationAnswer":
        """Map domain ClarificationAnswer to public JSON schema."""
        return cls(
            question_id=ans.question_id,
            selected_option_id=ans.selected_option_id,
            answer_text=ans.answer_text,
        )


class PublicClarificationRound(BaseModel):
    """One completed round of clarification questions and answers."""

    round_number: int
    questions: list[PublicClarificationQuestion] = Field(default_factory=list)
    answers: list[PublicClarificationAnswer] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, record: ClarificationRoundRecord) -> "PublicClarificationRound":
        """Map domain ClarificationRoundRecord to public JSON schema."""
        return cls(
            round_number=record.round_number,
            questions=[PublicClarificationQuestion.from_domain(q) for q in record.questions],
            answers=[PublicClarificationAnswer.from_domain(a) for a in record.answers],
        )


class PublicProcessingRun(BaseModel):
    """Public representation of a voice intelligence ProcessingRun."""

    run_id: str
    workspace_id: str
    use_case_id: str
    status: str
    retry_of_run_id: str | None = None

    pinned_recording_id: str
    pinned_transcription_attempt_id: str
    pinned_attempt_number: int
    pinned_recording_name: str
    pinned_transcript: str
    pinned_detected_language: str | None = None
    pinned_target_list_id: str | None = None
    pinned_applied_list_id: str | None = None
    pinned_applied_list_title: str | None = None

    recording_id: str | None = None
    transcription_attempt_id: str | None = None
    target_list_id: str | None = None
    applied_list_id: str | None = None

    base_revision: int | None = None
    applied_revision: int | None = None
    idempotency_key: str

    proposed_title: str | None = None
    proposed_description: str | None = None
    proposed_operations: list[dict[str, Any]] = Field(default_factory=list)
    summary: str = ""

    clarification_round: int = 0
    pending_clarifications: list[PublicClarificationQuestion] = Field(default_factory=list)
    clarification_history: list[PublicClarificationRound] = Field(default_factory=list)
    clarification_expires_at: str | None = None

    llm_provider: str | None = None
    llm_model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    llm_latency_ms: int | None = None

    error_code: str | None = None
    error_message: str | None = None
    recording_deleted_at: str | None = None
    list_deleted_at: str | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None

    @classmethod
    def from_domain(cls, run: ProcessingRun) -> "PublicProcessingRun":
        """Map domain ProcessingRun to public JSON without internal lease/fingerprint fields."""
        return cls(
            run_id=run.id,
            workspace_id=run.workspace_id,
            use_case_id=run.use_case_id,
            status=run.status.value,
            retry_of_run_id=run.retry_of_run_id,
            pinned_recording_id=run.pinned_recording_id,
            pinned_transcription_attempt_id=run.pinned_transcription_attempt_id,
            pinned_attempt_number=run.pinned_attempt_number,
            pinned_recording_name=run.pinned_recording_name,
            pinned_transcript=run.pinned_transcript,
            pinned_detected_language=run.pinned_detected_language,
            pinned_target_list_id=run.pinned_target_list_id,
            pinned_applied_list_id=run.pinned_applied_list_id,
            pinned_applied_list_title=run.pinned_applied_list_title,
            recording_id=run.recording_id,
            transcription_attempt_id=run.transcription_attempt_id,
            target_list_id=run.target_list_id,
            applied_list_id=run.applied_list_id,
            base_revision=run.base_revision,
            applied_revision=run.applied_revision,
            idempotency_key=run.idempotency_key,
            proposed_title=run.proposed_title,
            proposed_description=run.proposed_description,
            proposed_operations=[serialize_operation(op) for op in run.proposed_operations],
            summary=run.summary,
            clarification_round=run.clarification_round,
            pending_clarifications=[
                PublicClarificationQuestion.from_domain(q) for q in run.pending_clarifications
            ],
            clarification_history=[
                PublicClarificationRound.from_domain(r) for r in run.clarification_history
            ],
            clarification_expires_at=run.clarification_expires_at,
            llm_provider=run.llm_provider,
            llm_model=run.llm_model,
            input_tokens=run.input_tokens,
            output_tokens=run.output_tokens,
            llm_latency_ms=run.llm_latency_ms,
            error_code=run.error_code,
            error_message=run.error_message,
            recording_deleted_at=run.recording_deleted_at,
            list_deleted_at=run.list_deleted_at,
            created_at=run.created_at,
            updated_at=run.updated_at,
            completed_at=run.completed_at,
        )


class ProcessingRunResponse(BaseModel):
    """Single processing run payload with optional hydrated applied list."""

    success: bool = True
    run: PublicProcessingRun
    applied_list: PublicWorkspaceList | None = None


class ProcessingRunsListResponse(BaseModel):
    """Workspace processing run timeline response."""

    success: bool = True
    runs: list[PublicProcessingRun]
