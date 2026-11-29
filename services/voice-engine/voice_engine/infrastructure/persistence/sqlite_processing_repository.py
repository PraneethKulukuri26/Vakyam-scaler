"""SQLite ProcessingRepository and single-connection Unit of Work for Stage 3B."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from threading import RLock

from voice_engine.application.processing.ports import AppliedRunCommitResult
from voice_engine.core.errors import InfrastructureError
from voice_engine.domain.lists.entities import ListActorType, WorkspaceList
from voice_engine.domain.lists.operations import (
    ListOperation,
    deserialize_operation,
    serialize_operation,
)
from voice_engine.domain.processing import (
    ClarificationAnswer,
    ClarificationLimitExceededError,
    ClarificationQuestion,
    ClarificationRoundRecord,
    ProcessingClarificationExpiredError,
    ProcessingLeaseLostError,
    ProcessingRun,
    ProcessingRunNotFoundError,
    ProcessingRunStatus,
    ProcessingStaleRevisionError,
    ProcessingStateConflictError,
    RecordingNotReadyForProcessingError,
    deserialize_clarification_history,
    deserialize_clarification_questions,
    serialize_clarification_history,
    serialize_clarification_questions,
    validate_clarification_answers,
)
from voice_engine.domain.recordings.entities import ListRevisionProvenance
from voice_engine.domain.recordings.exceptions import (
    RecordingDeletionPendingError,
    RecordingNotFoundError,
    UserDeletionInProgressError,
    WorkspaceDeletionInProgressError,
)
from voice_engine.infrastructure.persistence.sqlite_list_repository import SQLiteListRepository
from voice_engine.infrastructure.persistence.sqlite_schema import (
    open_sqlite_connection,
    run_additive_migrations,
)
from voice_engine.use_cases.base import UseCaseProviderMetadata


def _serialize_operations(ops: tuple[ListOperation, ...]) -> str:
    return json.dumps([serialize_operation(op) for op in ops], ensure_ascii=False)


def _deserialize_operations(raw_json: str) -> tuple[ListOperation, ...]:
    parsed = json.loads(raw_json)
    if not isinstance(parsed, list):
        return ()
    return tuple(deserialize_operation(item) for item in parsed if isinstance(item, dict))


def _row_to_processing_run(row: sqlite3.Row) -> ProcessingRun:
    return ProcessingRun(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        workspace_id=str(row["workspace_id"]),
        use_case_id=str(row["use_case_id"]),
        retry_of_run_id=str(row["retry_of_run_id"]) if row["retry_of_run_id"] is not None else None,
        pinned_recording_id=str(row["pinned_recording_id"]),
        pinned_transcription_attempt_id=str(row["pinned_transcription_attempt_id"]),
        pinned_attempt_number=int(row["pinned_attempt_number"]),
        pinned_recording_name=str(row["pinned_recording_name"]),
        pinned_transcript=str(row["pinned_transcript"]),
        pinned_detected_language=(
            str(row["pinned_detected_language"])
            if row["pinned_detected_language"] is not None
            else None
        ),
        pinned_target_list_id=(
            str(row["pinned_target_list_id"]) if row["pinned_target_list_id"] is not None else None
        ),
        pinned_applied_list_id=(
            str(row["pinned_applied_list_id"])
            if row["pinned_applied_list_id"] is not None
            else None
        ),
        pinned_applied_list_title=(
            str(row["pinned_applied_list_title"])
            if row["pinned_applied_list_title"] is not None
            else None
        ),
        recording_id=str(row["recording_id"]) if row["recording_id"] is not None else None,
        transcription_attempt_id=(
            str(row["transcription_attempt_id"])
            if row["transcription_attempt_id"] is not None
            else None
        ),
        target_list_id=str(row["target_list_id"]) if row["target_list_id"] is not None else None,
        applied_list_id=str(row["applied_list_id"]) if row["applied_list_id"] is not None else None,
        base_revision=int(row["base_revision"]) if row["base_revision"] is not None else None,
        applied_revision=(
            int(row["applied_revision"]) if row["applied_revision"] is not None else None
        ),
        status=ProcessingRunStatus(str(row["status"])),
        worker_instance_id=str(row["worker_instance_id"]),
        execution_token=int(row["execution_token"]),
        idempotency_key=str(row["idempotency_key"]),
        request_fingerprint=str(row["request_fingerprint"]),
        proposed_title=str(row["proposed_title"]) if row["proposed_title"] is not None else None,
        proposed_description=(
            str(row["proposed_description"]) if row["proposed_description"] is not None else None
        ),
        proposed_operations=_deserialize_operations(str(row["proposed_operations_json"])),
        summary=str(row["summary"]),
        clarification_round=int(row["clarification_round"]),
        pending_clarifications=deserialize_clarification_questions(
            str(row["pending_clarifications_json"])
        ),
        clarification_history=deserialize_clarification_history(
            str(row["clarification_history_json"])
        ),
        clarification_expires_at=(
            str(row["clarification_expires_at"])
            if row["clarification_expires_at"] is not None
            else None
        ),
        llm_provider=str(row["llm_provider"]) if row["llm_provider"] is not None else None,
        llm_model=str(row["llm_model"]) if row["llm_model"] is not None else None,
        input_tokens=int(row["input_tokens"]) if row["input_tokens"] is not None else None,
        output_tokens=int(row["output_tokens"]) if row["output_tokens"] is not None else None,
        llm_latency_ms=int(row["llm_latency_ms"]) if row["llm_latency_ms"] is not None else None,
        error_code=str(row["error_code"]) if row["error_code"] is not None else None,
        error_message=str(row["error_message"]) if row["error_message"] is not None else None,
        recording_deleted_at=(
            str(row["recording_deleted_at"]) if row["recording_deleted_at"] is not None else None
        ),
        list_deleted_at=(
            str(row["list_deleted_at"]) if row["list_deleted_at"] is not None else None
        ),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        completed_at=str(row["completed_at"]) if row["completed_at"] is not None else None,
    )


def _expire_overdue_in_tx(
    conn: sqlite3.Connection,
    *,
    now_iso: str,
    run_id: str | None = None,
) -> int:
    if run_id is not None:
        cur = conn.execute(
            """
            UPDATE processing_runs
            SET status = 'expired',
                execution_token = execution_token + 1,
                clarification_expires_at = NULL,
                error_code = 'CLARIFICATION_EXPIRED',
                error_message = 'Clarification window expired after the allowed TTL.',
                completed_at = ?,
                updated_at = ?
            WHERE id = ?
              AND status = 'awaiting_clarification'
              AND clarification_expires_at IS NOT NULL
              AND clarification_expires_at <= ?
            """,
            (now_iso, now_iso, run_id, now_iso),
        )
        return cur.rowcount
    cur = conn.execute(
        """
        UPDATE processing_runs
        SET status = 'expired',
            execution_token = execution_token + 1,
            clarification_expires_at = NULL,
            error_code = 'CLARIFICATION_EXPIRED',
            error_message = 'Clarification window expired after the allowed TTL.',
            completed_at = ?,
            updated_at = ?
        WHERE status = 'awaiting_clarification'
          AND clarification_expires_at IS NOT NULL
          AND clarification_expires_at <= ?
        """,
        (now_iso, now_iso, now_iso),
    )
    return cur.rowcount


class SQLiteProcessingRepository:
    """Thread-safe SQLite repository managing ProcessingRuns with execution fencing."""

    def __init__(self, db_path: Path, *, lock: RLock | None = None) -> None:
        self._db_path = db_path
        self._lock = lock or RLock()

    def initialize(self) -> None:
        """Apply additive migrations up to version 3 for processing_runs persistence."""
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    run_additive_migrations(conn, max_version=3)
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to initialize SQLite processing schema.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def lookup_by_idempotency_key(
        self,
        *,
        user_id: str,
        workspace_id: str,
        idempotency_key: str,
        now_iso: str,
    ) -> ProcessingRun | None:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    """
                    SELECT * FROM processing_runs
                    WHERE user_id = ? AND workspace_id = ? AND idempotency_key = ?
                    """,
                    (user_id, workspace_id, idempotency_key),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    return None
                if _expire_overdue_in_tx(conn, now_iso=now_iso, run_id=str(row["id"])) > 0:
                    row = conn.execute(
                        "SELECT * FROM processing_runs WHERE id = ?",
                        (str(row["id"]),),
                    ).fetchone()
                    assert row is not None
                conn.execute("COMMIT")
                return _row_to_processing_run(row)
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to lookup processing idempotency key.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def create_idempotent_run(
        self,
        *,
        run: ProcessingRun,
        now_iso: str,
    ) -> tuple[ProcessingRun, bool]:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                existing_row = conn.execute(
                    """
                    SELECT * FROM processing_runs
                    WHERE user_id = ? AND workspace_id = ? AND idempotency_key = ?
                    """,
                    (run.user_id, run.workspace_id, run.idempotency_key),
                ).fetchone()
                if existing_row is not None:
                    if (
                        _expire_overdue_in_tx(conn, now_iso=now_iso, run_id=str(existing_row["id"]))
                        > 0
                    ):
                        existing_row = conn.execute(
                            "SELECT * FROM processing_runs WHERE id = ?",
                            (str(existing_row["id"]),),
                        ).fetchone()
                        assert existing_row is not None
                    conn.execute("COMMIT")
                    return _row_to_processing_run(existing_row), False

                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (run.user_id,),
                ).fetchone()
                if user_row is None or str(user_row["status"]) != "active":
                    raise UserDeletionInProgressError()

                ws_row = conn.execute(
                    "SELECT status FROM user_workspaces WHERE id = ? AND user_id = ?",
                    (run.workspace_id, run.user_id),
                ).fetchone()
                if ws_row is None or str(ws_row["status"]) != "active":
                    raise WorkspaceDeletionInProgressError()

                rec_row = conn.execute(
                    """
                    SELECT status FROM workspace_recordings
                    WHERE id = ? AND workspace_id = ? AND user_id = ?
                    """,
                    (run.pinned_recording_id, run.workspace_id, run.user_id),
                ).fetchone()
                if rec_row is None or str(rec_row["status"]) == "delete_pending":
                    raise RecordingNotFoundError()

                att_row = conn.execute(
                    """
                    SELECT status FROM recording_transcriptions
                    WHERE id = ? AND recording_id = ?
                    """,
                    (run.pinned_transcription_attempt_id, run.pinned_recording_id),
                ).fetchone()
                if att_row is None or str(att_row["status"]) != "succeeded":
                    raise RecordingNotReadyForProcessingError(
                        "Pinned transcription attempt is no longer succeeded."
                    )

                if run.target_list_id is not None:
                    lst_row = conn.execute(
                        """
                        SELECT current_revision FROM lists
                        WHERE id = ? AND workspace_id = ? AND user_id = ?
                        """,
                        (run.target_list_id, run.workspace_id, run.user_id),
                    ).fetchone()
                    if lst_row is None:
                        raise ProcessingStaleRevisionError(
                            "Target list no longer exists in this workspace."
                        )
                    if (
                        run.base_revision is not None
                        and int(lst_row["current_revision"]) != run.base_revision
                    ):
                        raise ProcessingStaleRevisionError(
                            expected_revision=run.base_revision,
                            actual_revision=int(lst_row["current_revision"]),
                        )

                conn.execute(
                    """
                    INSERT INTO processing_runs (
                        id, user_id, workspace_id, use_case_id, retry_of_run_id,
                        pinned_recording_id, pinned_transcription_attempt_id,
                        pinned_attempt_number, pinned_recording_name,
                        pinned_transcript, pinned_detected_language,
                        pinned_target_list_id, pinned_applied_list_id, pinned_applied_list_title,
                        recording_id, transcription_attempt_id, target_list_id, applied_list_id,
                        base_revision, applied_revision, status, worker_instance_id,
                        execution_token, idempotency_key, request_fingerprint,
                        proposed_title, proposed_description, proposed_operations_json, summary,
                        clarification_round, pending_clarifications_json,
                        clarification_history_json, clarification_expires_at,
                        llm_provider, llm_model, input_tokens, output_tokens, llm_latency_ms,
                        error_code, error_message, recording_deleted_at, list_deleted_at,
                        created_at, updated_at, completed_at
                    ) VALUES (
                        ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?
                    )
                    """,
                    (
                        run.id,
                        run.user_id,
                        run.workspace_id,
                        run.use_case_id,
                        run.retry_of_run_id,
                        run.pinned_recording_id,
                        run.pinned_transcription_attempt_id,
                        run.pinned_attempt_number,
                        run.pinned_recording_name,
                        run.pinned_transcript,
                        run.pinned_detected_language,
                        run.pinned_target_list_id,
                        run.pinned_applied_list_id,
                        run.pinned_applied_list_title,
                        run.recording_id,
                        run.transcription_attempt_id,
                        run.target_list_id,
                        run.applied_list_id,
                        run.base_revision,
                        run.applied_revision,
                        run.status.value,
                        run.worker_instance_id,
                        run.execution_token,
                        run.idempotency_key,
                        run.request_fingerprint,
                        run.proposed_title,
                        run.proposed_description,
                        _serialize_operations(run.proposed_operations),
                        run.summary,
                        run.clarification_round,
                        serialize_clarification_questions(run.pending_clarifications),
                        serialize_clarification_history(run.clarification_history),
                        run.clarification_expires_at,
                        run.llm_provider,
                        run.llm_model,
                        run.input_tokens,
                        run.output_tokens,
                        run.llm_latency_ms,
                        run.error_code,
                        run.error_message,
                        run.recording_deleted_at,
                        run.list_deleted_at,
                        run.created_at,
                        run.updated_at,
                        run.completed_at,
                    ),
                )
                created_row = conn.execute(
                    "SELECT * FROM processing_runs WHERE id = ?",
                    (run.id,),
                ).fetchone()
                assert created_row is not None
                conn.execute("COMMIT")
                return _row_to_processing_run(created_row), True
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to persist initial processing run.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def get_run_for_user(
        self,
        *,
        run_id: str,
        user_id: str,
        now_iso: str,
    ) -> ProcessingRun | None:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM processing_runs WHERE id = ? AND user_id = ?",
                    (run_id, user_id),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    return None
                if _expire_overdue_in_tx(conn, now_iso=now_iso, run_id=run_id) > 0:
                    row = conn.execute(
                        "SELECT * FROM processing_runs WHERE id = ?",
                        (run_id,),
                    ).fetchone()
                    assert row is not None
                conn.execute("COMMIT")
                return _row_to_processing_run(row)
            except sqlite3.Error as exc:
                conn.execute("ROLLBACK")
                raise InfrastructureError(
                    "Failed to retrieve processing run.",
                    error_code="DATABASE_ERROR",
                ) from exc
            finally:
                conn.close()

    def list_runs_for_workspace(
        self,
        *,
        workspace_id: str,
        user_id: str,
        now_iso: str,
        pinned_recording_id: str | None = None,
        limit: int = 50,
    ) -> list[ProcessingRun]:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    UPDATE processing_runs
                    SET status = 'expired',
                        execution_token = execution_token + 1,
                        clarification_expires_at = NULL,
                        error_code = 'CLARIFICATION_EXPIRED',
                        error_message = 'Clarification window expired after the allowed TTL.',
                        completed_at = ?,
                        updated_at = ?
                    WHERE workspace_id = ?
                      AND user_id = ?
                      AND status = 'awaiting_clarification'
                      AND clarification_expires_at IS NOT NULL
                      AND clarification_expires_at <= ?
                    """,
                    (now_iso, now_iso, workspace_id, user_id, now_iso),
                )
                if pinned_recording_id is not None:
                    rows = conn.execute(
                        """
                        SELECT * FROM processing_runs
                        WHERE workspace_id = ? AND user_id = ? AND pinned_recording_id = ?
                        ORDER BY created_at DESC
                        LIMIT ?
                        """,
                        (workspace_id, user_id, pinned_recording_id, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT * FROM processing_runs
                        WHERE workspace_id = ? AND user_id = ?
                        ORDER BY created_at DESC
                        LIMIT ?
                        """,
                        (workspace_id, user_id, limit),
                    ).fetchall()
                conn.execute("COMMIT")
                return [_row_to_processing_run(r) for r in rows]
            except sqlite3.Error as exc:
                conn.execute("ROLLBACK")
                raise InfrastructureError(
                    "Failed to list workspace processing runs.",
                    error_code="DATABASE_ERROR",
                ) from exc
            finally:
                conn.close()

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
        list_helper = SQLiteListRepository(self._db_path, lock=self._lock)
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM processing_runs WHERE id = ? AND user_id = ?",
                    (run_id, user_id),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    raise ProcessingRunNotFoundError()

                if _expire_overdue_in_tx(conn, now_iso=updated_at, run_id=run_id) > 0:
                    conn.execute("COMMIT")
                    raise ProcessingClarificationExpiredError()

                current = _row_to_processing_run(row)
                if current.status == ProcessingRunStatus.EXPIRED:
                    conn.execute("COMMIT")
                    raise ProcessingClarificationExpiredError()
                if current.status == ProcessingRunStatus.STALE:
                    conn.execute("COMMIT")
                    raise ProcessingStaleRevisionError()
                if current.status != ProcessingRunStatus.AWAITING_CLARIFICATION:
                    conn.execute("COMMIT")
                    raise ProcessingStateConflictError(
                        f"Cannot submit clarification for run in status '{current.status.value}'."
                    )

                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None or str(user_row["status"]) != "active":
                    raise UserDeletionInProgressError()

                ws_row = conn.execute(
                    "SELECT status FROM user_workspaces WHERE id = ? AND user_id = ?",
                    (current.workspace_id, user_id),
                ).fetchone()
                if ws_row is None or str(ws_row["status"]) != "active":
                    raise WorkspaceDeletionInProgressError()

                if current.recording_id is None:
                    raise RecordingNotFoundError()
                rec_row = conn.execute(
                    "SELECT status FROM workspace_recordings WHERE id = ?",
                    (current.recording_id,),
                ).fetchone()
                if rec_row is None or str(rec_row["status"]) == "delete_pending":
                    raise RecordingNotReadyForProcessingError(
                        "Source recording was deleted before clarification could complete.",
                        error_code="RECORDING_DELETED",
                    )

                hydrated_list: WorkspaceList | None = None
                if current.target_list_id is not None:
                    lst_row = conn.execute(
                        "SELECT * FROM lists WHERE id = ? AND user_id = ?",
                        (current.target_list_id, user_id),
                    ).fetchone()
                    actual_rev = int(lst_row["current_revision"]) if lst_row is not None else None
                    if lst_row is None or (
                        current.base_revision is not None and actual_rev != current.base_revision
                    ):
                        conn.execute(
                            """
                            UPDATE processing_runs
                            SET status = 'stale',
                                execution_token = execution_token + 1,
                                clarification_expires_at = NULL,
                                error_code = 'STALE_LIST_REVISION',
                                error_message = (
                                    'Target list changed while clarification was pending.'
                                ),
                                completed_at = ?,
                                updated_at = ?
                            WHERE id = ? AND status = 'awaiting_clarification'
                              AND execution_token = ?
                            """,
                            (updated_at, updated_at, run_id, current.execution_token),
                        )
                        conn.execute("COMMIT")
                        raise ProcessingStaleRevisionError(
                            expected_revision=current.base_revision,
                            actual_revision=actual_rev,
                        )
                    hydrated_list = list_helper._hydrate_list(conn, lst_row)

                if current.clarification_round >= max_rounds:
                    conn.execute(
                        """
                        UPDATE processing_runs
                        SET status = 'failed',
                            execution_token = execution_token + 1,
                            clarification_expires_at = NULL,
                            error_code = 'CLARIFICATION_LIMIT_EXCEEDED',
                            error_message = 'Maximum clarification rounds reached.',
                            completed_at = ?,
                            updated_at = ?
                        WHERE id = ? AND status = 'awaiting_clarification' AND execution_token = ?
                        """,
                        (updated_at, updated_at, run_id, current.execution_token),
                    )
                    conn.execute("COMMIT")
                    raise ClarificationLimitExceededError()

                # Validate answers BEFORE committing transition (keeps AWAITING_CLARIFICATION)
                normalized_answers = validate_clarification_answers(
                    pending_questions=current.pending_clarifications,
                    submitted_answers=answers,
                )
                next_round = current.clarification_round + 1
                new_history = current.clarification_history + (
                    ClarificationRoundRecord(
                        round_number=next_round,
                        questions=current.pending_clarifications,
                        answers=normalized_answers,
                    ),
                )
                cur = conn.execute(
                    """
                    UPDATE processing_runs
                    SET status = 'running',
                        worker_instance_id = ?,
                        execution_token = execution_token + 1,
                        clarification_round = ?,
                        pending_clarifications_json = '[]',
                        clarification_history_json = ?,
                        clarification_expires_at = NULL,
                        updated_at = ?
                    WHERE id = ? AND status = 'awaiting_clarification' AND execution_token = ?
                    """,
                    (
                        worker_instance_id,
                        next_round,
                        serialize_clarification_history(new_history),
                        updated_at,
                        run_id,
                        current.execution_token,
                    ),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    raise ProcessingStateConflictError(
                        "Clarification submission raced with another transition."
                    )

                updated_row = conn.execute(
                    "SELECT * FROM processing_runs WHERE id = ?",
                    (run_id,),
                ).fetchone()
                assert updated_row is not None
                conn.execute("COMMIT")
                return _row_to_processing_run(updated_row), hydrated_list
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to claim clarification round.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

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
        if status == ProcessingRunStatus.APPLIED:
            raise ValueError("APPLIED transitions must commit through ProcessingCommitUnitOfWork.")
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    UPDATE processing_runs
                    SET status = ?,
                        proposed_title = ?,
                        proposed_description = ?,
                        proposed_operations_json = ?,
                        summary = ?,
                        pending_clarifications_json = ?,
                        clarification_expires_at = ?,
                        llm_provider = COALESCE(?, llm_provider),
                        llm_model = COALESCE(?, llm_model),
                        input_tokens = COALESCE(?, input_tokens),
                        output_tokens = COALESCE(?, output_tokens),
                        llm_latency_ms = COALESCE(?, llm_latency_ms),
                        error_code = ?,
                        error_message = ?,
                        updated_at = ?,
                        completed_at = ?
                    WHERE id = ? AND status = 'running' AND execution_token = ?
                    """,
                    (
                        status.value,
                        proposed_title,
                        proposed_description,
                        _serialize_operations(proposed_operations),
                        summary,
                        serialize_clarification_questions(pending_clarifications),
                        clarification_expires_at,
                        provider_metadata.provider_name if provider_metadata else None,
                        provider_metadata.model if provider_metadata else None,
                        provider_metadata.input_tokens if provider_metadata else None,
                        provider_metadata.output_tokens if provider_metadata else None,
                        provider_metadata.latency_ms if provider_metadata else None,
                        error_code,
                        error_message,
                        updated_at,
                        completed_at,
                        run_id,
                        expected_execution_token,
                    ),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    raise ProcessingLeaseLostError()
                row = conn.execute(
                    "SELECT * FROM processing_runs WHERE id = ?",
                    (run_id,),
                ).fetchone()
                assert row is not None
                conn.execute("COMMIT")
                return _row_to_processing_run(row)
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to update processing run status.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def cancel_run(
        self,
        *,
        run_id: str,
        user_id: str,
        cancelled_at: str,
    ) -> ProcessingRun:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT status, execution_token FROM processing_runs "
                    "WHERE id = ? AND user_id = ?",
                    (run_id, user_id),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    raise ProcessingRunNotFoundError()
                if _expire_overdue_in_tx(conn, now_iso=cancelled_at, run_id=run_id) > 0:
                    conn.execute("COMMIT")
                    raise ProcessingClarificationExpiredError()
                if str(row["status"]) != ProcessingRunStatus.AWAITING_CLARIFICATION.value:
                    conn.execute("COMMIT")
                    raise ProcessingStateConflictError(
                        "Only AWAITING_CLARIFICATION runs can be cancelled "
                        f"(current: {row['status']})."
                    )
                cur = conn.execute(
                    """
                    UPDATE processing_runs
                    SET status = 'cancelled',
                        execution_token = execution_token + 1,
                        clarification_expires_at = NULL,
                        error_code = 'USER_CANCELLED',
                        error_message = 'Processing run cancelled by user.',
                        completed_at = ?,
                        updated_at = ?
                    WHERE id = ? AND user_id = ?
                      AND status = 'awaiting_clarification' AND execution_token = ?
                    """,
                    (cancelled_at, cancelled_at, run_id, user_id, int(row["execution_token"])),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    raise ProcessingStateConflictError("Run could not be cancelled cleanly.")
                updated_row = conn.execute(
                    "SELECT * FROM processing_runs WHERE id = ?",
                    (run_id,),
                ).fetchone()
                assert updated_row is not None
                conn.execute("COMMIT")
                return _row_to_processing_run(updated_row)
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to cancel processing run.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def delete_run(self, *, run_id: str, user_id: str) -> tuple[str, bool]:
        """Hard-delete a non-running run owned by user_id.

        Returns ``(pinned_recording_id, recording_still_referenced)`` so the caller can decide
        whether the source audio may also be removed.
        """
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT status, pinned_recording_id FROM processing_runs "
                    "WHERE id = ? AND user_id = ?",
                    (run_id, user_id),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    raise ProcessingRunNotFoundError()
                if str(row["status"]) == ProcessingRunStatus.RUNNING.value:
                    conn.execute("COMMIT")
                    raise ProcessingStateConflictError(
                        "This voice entry is still being processed. Try again in a moment."
                    )
                conn.execute(
                    "DELETE FROM processing_runs WHERE id = ? AND user_id = ?",
                    (run_id, user_id),
                )
                recording_id = str(row["pinned_recording_id"])
                remaining = conn.execute(
                    "SELECT 1 FROM processing_runs WHERE pinned_recording_id = ? LIMIT 1",
                    (recording_id,),
                ).fetchone()
                conn.execute("COMMIT")
                return recording_id, remaining is not None
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to delete processing run.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def reconcile_startup_state(
        self,
        *,
        current_worker_instance_id: str,
        now_iso: str,
    ) -> int:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                interrupted_cur = conn.execute(
                    """
                    UPDATE processing_runs
                    SET status = 'failed',
                        execution_token = execution_token + 1,
                        error_code = 'PROCESSING_INTERRUPTED',
                        error_message = (
                            'Previous processing run was interrupted before completion.'
                        ),
                        completed_at = ?,
                        updated_at = ?
                    WHERE status = 'running' AND worker_instance_id != ?
                    """,
                    (now_iso, now_iso, current_worker_instance_id),
                )
                expired_count = _expire_overdue_in_tx(conn, now_iso=now_iso)
                conn.execute("COMMIT")
                return interrupted_cur.rowcount + expired_count
            except sqlite3.Error as exc:
                conn.execute("ROLLBACK")
                raise InfrastructureError(
                    "Failed startup reconciliation for processing runs.",
                    error_code="DATABASE_ERROR",
                ) from exc
            finally:
                conn.close()


class SQLiteProcessingUnitOfWork:
    """Single-connection Unit of Work uniting list mutation, revision, provenance, & run commit."""

    def __init__(
        self,
        *,
        db_path: Path,
        list_repo: SQLiteListRepository,
        lock: RLock | None = None,
        test_failure_hook: Callable[[str], None] | None = None,
    ) -> None:
        self._db_path = db_path
        self._list_repo = list_repo
        self._lock = lock or RLock()
        self._test_failure_hook = test_failure_hook

    def _assert_lease_and_scope_in_tx(
        self,
        conn: sqlite3.Connection,
        *,
        run_id: str,
        user_id: str,
        expected_execution_token: int,
    ) -> sqlite3.Row:
        run_row = conn.execute(
            "SELECT * FROM processing_runs WHERE id = ? AND user_id = ?",
            (run_id, user_id),
        ).fetchone()
        if run_row is None:
            raise ProcessingRunNotFoundError()
        if (
            str(run_row["status"]) != ProcessingRunStatus.RUNNING.value
            or int(run_row["execution_token"]) != expected_execution_token
        ):
            raise ProcessingLeaseLostError()

        user_row = conn.execute(
            "SELECT status FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if user_row is None or str(user_row["status"]) != "active":
            raise UserDeletionInProgressError()

        ws_row = conn.execute(
            "SELECT status FROM user_workspaces WHERE id = ? AND user_id = ?",
            (str(run_row["workspace_id"]), user_id),
        ).fetchone()
        if ws_row is None or str(ws_row["status"]) != "active":
            raise WorkspaceDeletionInProgressError()

        if run_row["recording_id"] is None:
            raise RecordingNotFoundError()
        rec_row = conn.execute(
            "SELECT status FROM workspace_recordings WHERE id = ?",
            (str(run_row["recording_id"]),),
        ).fetchone()
        if rec_row is None or str(rec_row["status"]) == "delete_pending":
            raise RecordingDeletionPendingError()
        return run_row

    def _finalize_run_in_tx(
        self,
        conn: sqlite3.Connection,
        *,
        run_id: str,
        expected_execution_token: int,
        saved_list: WorkspaceList,
        proposed_title: str | None,
        proposed_description: str | None,
        operations: tuple[ListOperation, ...],
        summary: str,
        provider_metadata: UseCaseProviderMetadata | None,
        committed_at: str,
    ) -> ProcessingRun:
        cur = conn.execute(
            """
            UPDATE processing_runs
            SET status = 'applied',
                applied_list_id = ?,
                pinned_applied_list_id = ?,
                pinned_applied_list_title = ?,
                applied_revision = ?,
                proposed_title = COALESCE(?, proposed_title),
                proposed_description = COALESCE(?, proposed_description),
                proposed_operations_json = ?,
                summary = ?,
                llm_provider = COALESCE(?, llm_provider),
                llm_model = COALESCE(?, llm_model),
                input_tokens = COALESCE(?, input_tokens),
                output_tokens = COALESCE(?, output_tokens),
                llm_latency_ms = COALESCE(?, llm_latency_ms),
                error_code = NULL,
                error_message = NULL,
                updated_at = ?,
                completed_at = ?
            WHERE id = ? AND status = 'running' AND execution_token = ?
            """,
            (
                saved_list.id,
                saved_list.id,
                saved_list.title,
                saved_list.current_revision,
                proposed_title,
                proposed_description,
                _serialize_operations(operations),
                summary,
                provider_metadata.provider_name if provider_metadata else None,
                provider_metadata.model if provider_metadata else None,
                provider_metadata.input_tokens if provider_metadata else None,
                provider_metadata.output_tokens if provider_metadata else None,
                provider_metadata.latency_ms if provider_metadata else None,
                committed_at,
                committed_at,
                run_id,
                expected_execution_token,
            ),
        )
        if cur.rowcount != 1:
            raise ProcessingLeaseLostError()
        if self._test_failure_hook is not None:
            self._test_failure_hook("after_run_update")
        updated_row = conn.execute(
            "SELECT * FROM processing_runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        assert updated_row is not None
        return _row_to_processing_run(updated_row)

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
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                self._assert_lease_and_scope_in_tx(
                    conn,
                    run_id=run_id,
                    user_id=user_id,
                    expected_execution_token=expected_execution_token,
                )
                saved_list = self._list_repo.create_list_in_tx(
                    conn,
                    list_id=list_id,
                    workspace_id=workspace_id,
                    user_id=user_id,
                    title=title,
                    title_is_manual=title_is_manual,
                    description=description,
                    initial_operations=operations,
                    summary=list_revision_summary,
                    actor_type=ListActorType.VOICE,
                    actor_id=user_id,
                    created_at=committed_at,
                    provenance=provenance,
                )
                if self._test_failure_hook is not None:
                    self._test_failure_hook("after_list_write")
                updated_run = self._finalize_run_in_tx(
                    conn,
                    run_id=run_id,
                    expected_execution_token=expected_execution_token,
                    saved_list=saved_list,
                    proposed_title=proposed_title,
                    proposed_description=proposed_description,
                    operations=operations,
                    summary=run_summary,
                    provider_metadata=provider_metadata,
                    committed_at=committed_at,
                )
                conn.execute("COMMIT")
                return AppliedRunCommitResult(run=updated_run, saved_list=saved_list)
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to commit list creation and processing run atomically.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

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
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                self._assert_lease_and_scope_in_tx(
                    conn,
                    run_id=run_id,
                    user_id=user_id,
                    expected_execution_token=expected_execution_token,
                )
                saved_list = self._list_repo.apply_operations_in_tx(
                    conn,
                    list_id=list_id,
                    user_id=user_id,
                    expected_revision=expected_revision,
                    operations=operations,
                    actor_type=ListActorType.VOICE,
                    actor_id=user_id,
                    summary=list_revision_summary,
                    applied_at=committed_at,
                    provenance=provenance,
                )
                if self._test_failure_hook is not None:
                    self._test_failure_hook("after_list_write")
                updated_run = self._finalize_run_in_tx(
                    conn,
                    run_id=run_id,
                    expected_execution_token=expected_execution_token,
                    saved_list=saved_list,
                    proposed_title=None,
                    proposed_description=None,
                    operations=operations,
                    summary=run_summary,
                    provider_metadata=provider_metadata,
                    committed_at=committed_at,
                )
                conn.execute("COMMIT")
                return AppliedRunCommitResult(run=updated_run, saved_list=saved_list)
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to commit list update and processing run atomically.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()
