"""Pure domain entity for Phase 3 voice intelligence ProcessingRun."""

from dataclasses import dataclass

from voice_engine.domain.lists.operations import ListOperation
from voice_engine.domain.processing.clarifications import (
    ClarificationQuestion,
    ClarificationRoundRecord,
)
from voice_engine.domain.processing.exceptions import ProcessingDomainError
from voice_engine.domain.processing.lifecycle import (
    NON_TERMINAL_PROCESSING_STATUSES,
    ProcessingRunStatus,
)


@dataclass(frozen=True)
class ProcessingRun:
    """Auditable voice processing execution run with pinned provenance and fencing."""

    id: str
    user_id: str
    workspace_id: str
    use_case_id: str
    retry_of_run_id: str | None

    # Immutable historical identifiers (preserved even when source recording or list is deleted)
    pinned_recording_id: str
    pinned_transcription_attempt_id: str
    pinned_attempt_number: int
    pinned_recording_name: str
    pinned_transcript: str
    pinned_detected_language: str | None
    pinned_target_list_id: str | None
    pinned_applied_list_id: str | None
    pinned_applied_list_title: str | None

    # Nullable live foreign-key links (cleared on entity deletion via ON DELETE SET NULL)
    recording_id: str | None
    transcription_attempt_id: str | None
    target_list_id: str | None
    applied_list_id: str | None

    base_revision: int | None
    applied_revision: int | None
    status: ProcessingRunStatus
    worker_instance_id: str
    execution_token: int
    idempotency_key: str
    request_fingerprint: str

    proposed_title: str | None
    proposed_description: str | None
    proposed_operations: tuple[ListOperation, ...]
    summary: str

    clarification_round: int
    pending_clarifications: tuple[ClarificationQuestion, ...]
    clarification_history: tuple[ClarificationRoundRecord, ...]
    clarification_expires_at: str | None

    llm_provider: str | None
    llm_model: str | None
    input_tokens: int | None
    output_tokens: int | None
    llm_latency_ms: int | None
    error_code: str | None
    error_message: str | None
    recording_deleted_at: str | None
    list_deleted_at: str | None
    created_at: str
    updated_at: str
    completed_at: str | None

    def __post_init__(self) -> None:
        if not self.id or not self.user_id or not self.workspace_id or not self.use_case_id:
            raise ProcessingDomainError("ProcessingRun identity fields must not be empty.")
        if not self.pinned_recording_id or not self.pinned_transcription_attempt_id:
            raise ProcessingDomainError("Pinned source provenance fields must not be empty.")
        if self.pinned_attempt_number < 1:
            raise ProcessingDomainError("pinned_attempt_number must be >= 1.")
        if self.execution_token < 1:
            raise ProcessingDomainError("execution_token must be >= 1.")
        if self.clarification_round < 0:
            raise ProcessingDomainError("clarification_round must be >= 0.")
        if self.status in NON_TERMINAL_PROCESSING_STATUSES:
            if self.completed_at is not None:
                raise ProcessingDomainError(
                    "Non-terminal ProcessingRun must have completed_at=None."
                )
        elif self.completed_at is None:
            raise ProcessingDomainError("Terminal ProcessingRun requires completed_at timestamp.")
        if self.status == ProcessingRunStatus.AWAITING_CLARIFICATION:
            if not self.clarification_expires_at:
                raise ProcessingDomainError(
                    "AWAITING_CLARIFICATION run requires clarification_expires_at."
                )
        elif self.clarification_expires_at is not None:
            raise ProcessingDomainError(
                "clarification_expires_at must be None outside AWAITING_CLARIFICATION."
            )
