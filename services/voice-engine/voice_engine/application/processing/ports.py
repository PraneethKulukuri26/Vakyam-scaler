"""Persistence and atomic Unit-of-Work ports for Phase 3 processing orchestration."""

from dataclasses import dataclass
from typing import Protocol

from voice_engine.domain.lists.entities import WorkspaceList
from voice_engine.domain.lists.operations import ListOperation
from voice_engine.domain.processing.clarifications import (
    ClarificationAnswer,
    ClarificationQuestion,
)
from voice_engine.domain.processing.entities import ProcessingRun
from voice_engine.domain.processing.lifecycle import ProcessingRunStatus
from voice_engine.domain.recordings.entities import ListRevisionProvenance
from voice_engine.use_cases.base import UseCaseProviderMetadata


@dataclass(frozen=True)
class AppliedRunCommitResult:
    """Atomically persisted result pairing updated/created WorkspaceList with ProcessingRun."""

    run: ProcessingRun
    saved_list: WorkspaceList


class ProcessingRepository(Protocol):
    """Repository port managing durable fenced ProcessingRuns and clarification history."""

    def initialize(self) -> None:
        """Apply schemas required for processing_runs persistence."""
        ...

    def lookup_by_idempotency_key(
        self,
        *,
        user_id: str,
        workspace_id: str,
        idempotency_key: str,
        now_iso: str,
    ) -> ProcessingRun | None:
        """Fetch existing run by idempotency key (enforcing lazy clarification expiry)."""
        ...

    def create_idempotent_run(
        self,
        *,
        run: ProcessingRun,
        now_iso: str,
    ) -> tuple[ProcessingRun, bool]:
        """Claim a new RUNNING row inside BEGIN IMMEDIATE or return an existing same-key run."""
        ...

    def get_run_for_user(
        self,
        *,
        run_id: str,
        user_id: str,
        now_iso: str,
    ) -> ProcessingRun | None:
        """Load a single run owned by user_id, transitioning expired clarifications if overdue."""
        ...

    def list_runs_for_workspace(
        self,
        *,
        workspace_id: str,
        user_id: str,
        now_iso: str,
        pinned_recording_id: str | None = None,
        limit: int = 50,
    ) -> list[ProcessingRun]:
        """List workspace processing runs newest-first (optionally filtered by recording)."""
        ...

    def claim_clarification_round(
        self,
        *,
        run_id: str,
        user_id: str,
        answers: tuple[ClarificationAnswer, ...],
        worker_instance_id: str,
        updated_at: str,
        max_rounds: int,
    ) -> tuple[ProcessingRun, WorkspaceList | None]:
        """Atomically verify expiry, list revision, and answers; claim RUNNING with new token."""
        ...

    def complete_non_apply_outcome(
        self,
        *,
        run_id: str,
        expected_execution_token: int,
        status: ProcessingRunStatus,
        updated_at: str,
        completed_at: str | None,
        pending_clarifications: tuple[ClarificationQuestion, ...] = (),
        clarification_expires_at: str | None = None,
        proposed_title: str | None = None,
        proposed_description: str | None = None,
        proposed_operations: tuple[ListOperation, ...] = (),
        summary: str = "",
        provider_metadata: UseCaseProviderMetadata | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> ProcessingRun:
        """Persist non-APPLIED outcome enforcing status='running' AND execution_token match."""
        ...

    def cancel_run(
        self,
        *,
        run_id: str,
        user_id: str,
        cancelled_at: str,
    ) -> ProcessingRun:
        """Cancel an AWAITING_CLARIFICATION run owned by user_id and advance fencing token."""
        ...

    def delete_run(self, *, run_id: str, user_id: str) -> tuple[str, bool]:
        """Hard-delete a non-running run; return (pinned_recording_id, still_referenced)."""
        ...

    def reconcile_startup_state(
        self,
        *,
        current_worker_instance_id: str,
        now_iso: str,
    ) -> int:
        """Fail stale RUNNING runs from dead workers and expire overdue clarifications."""
        ...


class ProcessingCommitUnitOfWork(Protocol):
    """Single-connection Unit of Work uniting list mutation, revision, provenance, & run commit."""

    def commit_create_and_apply_run(
        self,
        *,
        run_id: str,
        user_id: str,
        workspace_id: str,
        expected_execution_token: int,
        list_id: str,
        title: str,
        title_is_manual: bool,
        description: str | None,
        operations: tuple[ListOperation, ...],
        list_revision_summary: str,
        run_summary: str,
        provenance: ListRevisionProvenance,
        proposed_title: str | None,
        proposed_description: str | None,
        provider_metadata: UseCaseProviderMetadata | None,
        committed_at: str,
    ) -> AppliedRunCommitResult:
        """Create list + rev v1 + provenance + transition run to APPLIED in one tx."""
        ...

    def commit_update_and_apply_run(
        self,
        *,
        run_id: str,
        user_id: str,
        expected_execution_token: int,
        list_id: str,
        expected_revision: int,
        operations: tuple[ListOperation, ...],
        list_revision_summary: str,
        run_summary: str,
        provenance: ListRevisionProvenance,
        provider_metadata: UseCaseProviderMetadata | None,
        committed_at: str,
    ) -> AppliedRunCommitResult:
        """Update list + next rev + provenance + transition run to APPLIED in one tx."""
        ...
