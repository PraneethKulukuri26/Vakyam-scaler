"""Thread-safe SQLite repository for recordings, attempt history, intents, and links."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock

from voice_engine.application.recordings.dto import (
    DeletingWorkspaceRef,
    InterruptedAttemptRef,
    ListLinkedRecordingItem,
    PendingDeleteRecordingRef,
    ScopedCleanupPlan,
    StartupReconciliationPlan,
)
from voice_engine.application.transcription.dto import TranscriptionResult
from voice_engine.core.errors import ApplicationError, InfrastructureError
from voice_engine.domain.audio.value_objects import AudioFormat
from voice_engine.domain.lists.exceptions import ListNotFoundError
from voice_engine.domain.recordings.entities import (
    ListRecordingLink,
    Recording,
    RecordingTranscriptionAttempt,
    RecordingWithHistory,
)
from voice_engine.domain.recordings.exceptions import (
    RecordingDeletionPendingError,
    RecordingLinkConflictError,
    RecordingLinkValidationError,
    RecordingNotFoundError,
    RecordingTranscriptionInProgressError,
    UserDeletionInProgressError,
    WorkspaceDeletionInProgressError,
)
from voice_engine.domain.recordings.lifecycle import (
    RecordingLinkType,
    RecordingStatus,
    TranscriptionAttemptStatus,
    validate_can_begin_attempt,
    validate_can_mark_delete_pending,
)
from voice_engine.domain.transcription.entities import TranscriptSegment
from voice_engine.domain.transcription.exceptions import UnsupportedProviderCapabilityError
from voice_engine.domain.transcription.schemas import TranscriptionMode
from voice_engine.infrastructure.persistence.sqlite_schema import (
    open_sqlite_connection,
    run_additive_migrations,
)


def _row_to_recording(row: sqlite3.Row) -> Recording:
    return Recording(
        id=str(row["id"]),
        workspace_id=str(row["workspace_id"]),
        user_id=str(row["user_id"]),
        original_filename=str(row["original_filename"]),
        mime_type=str(row["mime_type"]),
        detected_format=AudioFormat(str(row["detected_format"])),
        file_size_bytes=int(row["file_size_bytes"]),
        duration_ms=int(row["duration_ms"]) if row["duration_ms"] is not None else None,
        sample_rate=int(row["sample_rate"]) if row["sample_rate"] is not None else None,
        channels=int(row["channels"]) if row["channels"] is not None else None,
        bit_depth=int(row["bit_depth"]) if row["bit_depth"] is not None else None,
        sha256=str(row["sha256"]),
        storage_key=str(row["storage_key"]),
        status=RecordingStatus(str(row["status"])),
        attempt_count=int(row["attempt_count"]),
        latest_transcription_id=(
            str(row["latest_transcription_id"])
            if row["latest_transcription_id"] is not None
            else None
        ),
        last_error_code=(
            str(row["last_error_code"]) if row["last_error_code"] is not None else None
        ),
        last_error_message=(
            str(row["last_error_message"]) if row["last_error_message"] is not None else None
        ),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        transcribed_at=(str(row["transcribed_at"]) if row["transcribed_at"] is not None else None),
    )


def _deserialize_segments(raw_json: str | None) -> tuple[TranscriptSegment, ...] | None:
    if raw_json is None:
        return None
    parsed = json.loads(raw_json)
    if parsed is None:
        return None
    return tuple(
        TranscriptSegment(
            text=str(seg["text"]),
            start_ms=int(seg["start_ms"]),
            end_ms=int(seg["end_ms"]),
        )
        for seg in parsed
    )


def _row_to_attempt(row: sqlite3.Row) -> RecordingTranscriptionAttempt:
    return RecordingTranscriptionAttempt(
        id=str(row["id"]),
        recording_id=str(row["recording_id"]),
        attempt_number=int(row["attempt_number"]),
        status=TranscriptionAttemptStatus(str(row["status"])),
        requested_language=(
            str(row["requested_language"]) if row["requested_language"] is not None else None
        ),
        auto_detect_language=bool(row["auto_detect_language"]),
        mode=TranscriptionMode(str(row["mode"])),
        include_segments=bool(row["include_segments"]),
        vocabulary_hints=tuple(json.loads(str(row["vocabulary_hints_json"]))),
        session_id=str(row["session_id"]) if row["session_id"] is not None else None,
        worker_instance_id=str(row["worker_instance_id"]),
        transcription_id=(
            str(row["transcription_id"]) if row["transcription_id"] is not None else None
        ),
        transcript=str(row["transcript"]) if row["transcript"] is not None else None,
        detected_language=(
            str(row["detected_language"]) if row["detected_language"] is not None else None
        ),
        language_confidence=(
            float(row["language_confidence"]) if row["language_confidence"] is not None else None
        ),
        segments=_deserialize_segments(
            str(row["segments_json"]) if row["segments_json"] is not None else None
        ),
        provider_name=str(row["provider_name"]) if row["provider_name"] is not None else None,
        provider_model=str(row["provider_model"]) if row["provider_model"] is not None else None,
        provider_latency_ms=(
            int(row["provider_latency_ms"]) if row["provider_latency_ms"] is not None else None
        ),
        processing_latency_ms=(
            int(row["processing_latency_ms"]) if row["processing_latency_ms"] is not None else None
        ),
        audio_metadata_json=(
            str(row["audio_metadata_json"]) if row["audio_metadata_json"] is not None else None
        ),
        request_id=str(row["request_id"]) if row["request_id"] is not None else None,
        error_code=str(row["error_code"]) if row["error_code"] is not None else None,
        error_message=str(row["error_message"]) if row["error_message"] is not None else None,
        created_at=str(row["created_at"]),
        completed_at=str(row["completed_at"]) if row["completed_at"] is not None else None,
    )


def _row_to_link(row: sqlite3.Row) -> ListRecordingLink:
    return ListRecordingLink(
        id=str(row["id"]),
        list_id=str(row["list_id"]),
        recording_id=str(row["recording_id"]),
        transcription_attempt_id=(
            str(row["transcription_attempt_id"])
            if row["transcription_attempt_id"] is not None
            else None
        ),
        revision_number=(
            int(row["revision_number"]) if row["revision_number"] is not None else None
        ),
        link_type=RecordingLinkType(str(row["link_type"])),
        created_at=str(row["created_at"]),
    )


class SQLiteRecordingRepository:
    """SQLite persistence implementing RecordingRepository with BEGIN IMMEDIATE transactions."""

    def __init__(self, db_path: Path, *, lock: RLock | None = None) -> None:
        self._db_path = db_path
        self._lock = lock or RLock()

    @staticmethod
    def _has_processing_runs_table(conn: sqlite3.Connection) -> bool:
        return (
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='processing_runs'"
            ).fetchone()
            is not None
        )

    @classmethod
    def _cancel_active_processing_runs_in_tx(
        cls,
        conn: sqlite3.Connection,
        *,
        where_clause: str,
        params: tuple[object, ...],
        error_code: str,
        error_message: str,
        now_iso: str,
        mark_recording_deleted: bool = False,
    ) -> None:
        if not cls._has_processing_runs_table(conn):
            return
        set_deleted_cols = (
            ", recording_deleted_at = COALESCE(recording_deleted_at, ?), "
            "recording_id = NULL, transcription_attempt_id = NULL"
            if mark_recording_deleted
            else ""
        )
        all_params: tuple[object, ...] = (
            (error_code, error_message, now_iso, now_iso, now_iso, *params)
            if mark_recording_deleted
            else (error_code, error_message, now_iso, now_iso, *params)
        )
        conn.execute(
            f"""
            UPDATE processing_runs
            SET status = CASE
                    WHEN status IN ('running', 'awaiting_clarification') THEN 'cancelled'
                    ELSE status
                END,
                execution_token = CASE
                    WHEN status IN ('running', 'awaiting_clarification') THEN execution_token + 1
                    ELSE execution_token
                END,
                clarification_expires_at = CASE
                    WHEN status IN ('running', 'awaiting_clarification') THEN NULL
                    ELSE clarification_expires_at
                END,
                error_code = CASE
                    WHEN status IN ('running', 'awaiting_clarification') THEN ?
                    ELSE error_code
                END,
                error_message = CASE
                    WHEN status IN ('running', 'awaiting_clarification') THEN ?
                    ELSE error_message
                END,
                completed_at = CASE
                    WHEN status IN ('running', 'awaiting_clarification') THEN ?
                    ELSE completed_at
                END,
                updated_at = CASE
                    WHEN status IN ('running', 'awaiting_clarification') THEN ?
                    ELSE updated_at
                END{set_deleted_cols}
            WHERE {where_clause}
            """,
            all_params,
        )

    def initialize(self) -> None:
        """Apply additive versioned schema migrations."""
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    run_additive_migrations(conn, max_version=2)
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to initialize SQLite recording schema.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def _hydrate_with_history(
        self,
        conn: sqlite3.Connection,
        rec_row: sqlite3.Row,
    ) -> RecordingWithHistory:
        recording = _row_to_recording(rec_row)
        att_rows = conn.execute(
            """
            SELECT * FROM recording_transcriptions
            WHERE recording_id = ?
            ORDER BY attempt_number DESC
            """,
            (recording.id,),
        ).fetchall()
        attempts = tuple(_row_to_attempt(row) for row in att_rows)
        latest: RecordingTranscriptionAttempt | None = None
        if recording.latest_transcription_id is not None:
            for att in attempts:
                if att.id == recording.latest_transcription_id:
                    latest = att
                    break
        return RecordingWithHistory(
            recording=recording,
            latest_transcription=latest,
            attempts=attempts,
        )

    def workspace_exists_for_user(self, *, workspace_id: str, user_id: str) -> bool:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    row = conn.execute(
                        """
                        SELECT 1
                        FROM user_workspaces w
                        INNER JOIN users u ON u.id = w.user_id
                        WHERE w.id = ? AND w.user_id = ?
                          AND w.status = 'active' AND u.status = 'active'
                        """,
                        (workspace_id, user_id),
                    ).fetchone()
                    return row is not None
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to verify workspace ownership.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def register_upload_intent(
        self,
        *,
        storage_key: str,
        user_id: str,
        workspace_id: str,
        worker_instance_id: str,
        created_at: str,
    ) -> None:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None or str(user_row["status"]) != "active":
                    raise UserDeletionInProgressError()

                ws_row = conn.execute(
                    "SELECT status FROM user_workspaces WHERE id = ? AND user_id = ?",
                    (workspace_id, user_id),
                ).fetchone()
                if ws_row is None:
                    raise ApplicationError(
                        "Workspace not found or you do not have access to it.",
                        error_code="WORKSPACE_NOT_FOUND",
                        status_code=404,
                    )
                if str(ws_row["status"]) != "active":
                    raise WorkspaceDeletionInProgressError()

                conn.execute(
                    """
                    INSERT INTO recording_upload_intents (
                        storage_key, user_id, workspace_id, worker_instance_id, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (storage_key, user_id, workspace_id, worker_instance_id, created_at),
                )
                conn.execute("COMMIT")
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to register upload intent.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def clear_upload_intent(self, *, storage_key: str) -> bool:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    "DELETE FROM recording_upload_intents WHERE storage_key = ?",
                    (storage_key,),
                )
                conn.execute("COMMIT")
                return cur.rowcount > 0
            except sqlite3.Error as exc:
                conn.execute("ROLLBACK")
                raise InfrastructureError(
                    "Failed to clear upload intent.",
                    error_code="DATABASE_ERROR",
                ) from exc
            finally:
                conn.close()

    def create_recording_from_intent(self, *, recording: Recording) -> Recording:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (recording.user_id,),
                ).fetchone()
                if user_row is None or str(user_row["status"]) != "active":
                    raise UserDeletionInProgressError()

                ws_row = conn.execute(
                    "SELECT status FROM user_workspaces WHERE id = ? AND user_id = ?",
                    (recording.workspace_id, recording.user_id),
                ).fetchone()
                if ws_row is None:
                    raise ApplicationError(
                        "Workspace not found or you do not have access to it.",
                        error_code="WORKSPACE_NOT_FOUND",
                        status_code=404,
                    )
                if str(ws_row["status"]) != "active":
                    raise WorkspaceDeletionInProgressError()

                conn.execute(
                    """
                    INSERT INTO workspace_recordings (
                        id, workspace_id, user_id, original_filename, mime_type,
                        detected_format, file_size_bytes, duration_ms, sample_rate,
                        channels, bit_depth, sha256, storage_key, status,
                        attempt_count, latest_transcription_id, last_error_code,
                        last_error_message, created_at, updated_at, transcribed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        recording.id,
                        recording.workspace_id,
                        recording.user_id,
                        recording.original_filename,
                        recording.mime_type,
                        recording.detected_format.value,
                        recording.file_size_bytes,
                        recording.duration_ms,
                        recording.sample_rate,
                        recording.channels,
                        recording.bit_depth,
                        recording.sha256,
                        recording.storage_key,
                        recording.status.value,
                        recording.attempt_count,
                        recording.latest_transcription_id,
                        recording.last_error_code,
                        recording.last_error_message,
                        recording.created_at,
                        recording.updated_at,
                        recording.transcribed_at,
                    ),
                )
                conn.execute(
                    "DELETE FROM recording_upload_intents WHERE storage_key = ?",
                    (recording.storage_key,),
                )
                saved = conn.execute(
                    "SELECT * FROM workspace_recordings WHERE id = ?",
                    (recording.id,),
                ).fetchone()
                conn.execute("COMMIT")
                assert saved is not None
                return _row_to_recording(saved)
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to persist workspace recording.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def get_recording_for_user(
        self,
        *,
        recording_id: str,
        user_id: str,
    ) -> RecordingWithHistory | None:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    row = conn.execute(
                        """
                        SELECT r.*
                        FROM workspace_recordings r
                        INNER JOIN user_workspaces w
                            ON w.id = r.workspace_id AND w.user_id = r.user_id
                        INNER JOIN users u ON u.id = r.user_id
                        WHERE r.id = ? AND r.user_id = ?
                          AND r.status != 'delete_pending'
                          AND w.status = 'active' AND u.status = 'active'
                        """,
                        (recording_id, user_id),
                    ).fetchone()
                    return self._hydrate_with_history(conn, row) if row is not None else None
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to retrieve workspace recording.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def list_workspace_recordings(
        self,
        *,
        workspace_id: str,
        user_id: str,
    ) -> list[RecordingWithHistory]:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    rows = conn.execute(
                        """
                        SELECT r.*
                        FROM workspace_recordings r
                        INNER JOIN user_workspaces w
                            ON w.id = r.workspace_id AND w.user_id = r.user_id
                        INNER JOIN users u ON u.id = r.user_id
                        WHERE r.workspace_id = ? AND r.user_id = ?
                          AND r.status != 'delete_pending'
                          AND w.status = 'active' AND u.status = 'active'
                        ORDER BY r.created_at DESC
                        """,
                        (workspace_id, user_id),
                    ).fetchall()
                    return [self._hydrate_with_history(conn, row) for row in rows]
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to list workspace recordings.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def begin_transcription_attempt(
        self,
        *,
        recording_id: str,
        user_id: str,
        attempt_id: str,
        requested_language: str | None,
        auto_detect_language: bool,
        mode: TranscriptionMode,
        include_segments: bool,
        vocabulary_hints: tuple[str, ...],
        session_id: str | None,
        worker_instance_id: str,
        started_at: str,
        force: bool,
        max_duration_ms: int | None = None,
        provider_name: str = "",
        provider_model: str = "",
    ) -> tuple[Recording, RecordingTranscriptionAttempt]:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                rec_row = conn.execute(
                    "SELECT * FROM workspace_recordings WHERE id = ? AND user_id = ?",
                    (recording_id, user_id),
                ).fetchone()
                if rec_row is None:
                    raise RecordingNotFoundError()

                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None:
                    raise RecordingNotFoundError()
                if str(user_row["status"]) != "active":
                    raise RecordingDeletionPendingError(
                        "Cannot transcribe recording while user account deletion is in progress."
                    )

                ws_row = conn.execute(
                    "SELECT status FROM user_workspaces WHERE id = ? AND user_id = ?",
                    (str(rec_row["workspace_id"]), user_id),
                ).fetchone()
                if ws_row is None:
                    raise RecordingNotFoundError()
                if str(ws_row["status"]) != "active":
                    raise RecordingDeletionPendingError(
                        "Cannot transcribe recording while workspace deletion is in progress."
                    )

                current_status = RecordingStatus(str(rec_row["status"]))
                validate_can_begin_attempt(current_status, force=force)

                if max_duration_ms is not None:
                    raw_duration = rec_row["duration_ms"]
                    dur_val = int(raw_duration) if raw_duration is not None else None
                    if dur_val is None:
                        raise UnsupportedProviderCapabilityError(
                            f"Audio duration could not be verified against provider "
                            f"'{provider_name}' maximum limit ({max_duration_ms} ms).",
                            details={
                                "provider_name": provider_name,
                                "provider_model": provider_model,
                                "max_duration_ms": max_duration_ms,
                                "audio_duration_ms": None,
                            },
                        )
                    if dur_val > max_duration_ms:
                        raise UnsupportedProviderCapabilityError(
                            f"Audio duration ({dur_val} ms) exceeds provider "
                            f"'{provider_name}' maximum limit ({max_duration_ms} ms).",
                            details={
                                "provider_name": provider_name,
                                "provider_model": provider_model,
                                "max_duration_ms": max_duration_ms,
                                "audio_duration_ms": dur_val,
                            },
                        )

                max_row = conn.execute(
                    "SELECT COALESCE(MAX(attempt_number), 0) + 1 AS next_attempt "
                    "FROM recording_transcriptions WHERE recording_id = ?",
                    (recording_id,),
                ).fetchone()
                next_attempt = int(max_row["next_attempt"]) if max_row is not None else 1

                conn.execute(
                    """
                    INSERT INTO recording_transcriptions (
                        id, recording_id, attempt_number, status,
                        requested_language, auto_detect_language, mode,
                        include_segments, vocabulary_hints_json, session_id,
                        worker_instance_id, created_at, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        attempt_id,
                        recording_id,
                        next_attempt,
                        TranscriptionAttemptStatus.IN_PROGRESS.value,
                        requested_language,
                        1 if auto_detect_language else 0,
                        mode.value,
                        1 if include_segments else 0,
                        json.dumps(list(vocabulary_hints), ensure_ascii=False),
                        session_id,
                        worker_instance_id,
                        started_at,
                    ),
                )
                conn.execute(
                    """
                    UPDATE workspace_recordings
                    SET status = ?,
                        attempt_count = ?,
                        last_error_code = NULL,
                        last_error_message = NULL,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        RecordingStatus.TRANSCRIBING.value,
                        next_attempt,
                        started_at,
                        recording_id,
                    ),
                )
                updated_rec = conn.execute(
                    "SELECT * FROM workspace_recordings WHERE id = ?",
                    (recording_id,),
                ).fetchone()
                created_att = conn.execute(
                    "SELECT * FROM recording_transcriptions WHERE id = ?",
                    (attempt_id,),
                ).fetchone()
                conn.execute("COMMIT")
                assert updated_rec is not None and created_att is not None
                return _row_to_recording(updated_rec), _row_to_attempt(created_att)
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to start recording transcription attempt.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def complete_transcription_attempt_success(
        self,
        *,
        recording_id: str,
        attempt_id: str,
        result: TranscriptionResult,
        completed_at: str,
    ) -> RecordingWithHistory:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                att_row = conn.execute(
                    "SELECT status FROM recording_transcriptions WHERE id = ? AND recording_id = ?",
                    (attempt_id, recording_id),
                ).fetchone()
                if att_row is None:
                    raise RecordingNotFoundError()
                if str(att_row["status"]) != TranscriptionAttemptStatus.IN_PROGRESS.value:
                    raise RecordingTranscriptionInProgressError(
                        "Transcription attempt is no longer in progress."
                    )

                segments_json = (
                    json.dumps(
                        [
                            {"text": s.text, "start_ms": s.start_ms, "end_ms": s.end_ms}
                            for s in result.segments
                        ],
                        ensure_ascii=False,
                    )
                    if result.segments is not None
                    else None
                )
                conn.execute(
                    """
                    UPDATE recording_transcriptions
                    SET status = ?,
                        transcription_id = ?,
                        transcript = ?,
                        detected_language = ?,
                        language_confidence = ?,
                        segments_json = ?,
                        provider_name = ?,
                        provider_model = ?,
                        provider_latency_ms = ?,
                        processing_latency_ms = ?,
                        audio_metadata_json = ?,
                        request_id = ?,
                        error_code = NULL,
                        error_message = NULL,
                        completed_at = ?
                    WHERE id = ? AND recording_id = ?
                    """,
                    (
                        TranscriptionAttemptStatus.SUCCEEDED.value,
                        result.transcription_id,
                        result.transcript,
                        result.detected_language,
                        result.language_confidence,
                        segments_json,
                        result.provider_name,
                        result.provider_model,
                        result.provider_latency_ms,
                        result.processing_latency_ms,
                        json.dumps(result.audio_metadata, ensure_ascii=False),
                        result.request_id,
                        completed_at,
                        attempt_id,
                        recording_id,
                    ),
                )
                conn.execute(
                    """
                    UPDATE workspace_recordings
                    SET status = ?,
                        latest_transcription_id = ?,
                        last_error_code = NULL,
                        last_error_message = NULL,
                        updated_at = ?,
                        transcribed_at = ?
                    WHERE id = ?
                    """,
                    (
                        RecordingStatus.TRANSCRIBED.value,
                        attempt_id,
                        completed_at,
                        completed_at,
                        recording_id,
                    ),
                )
                rec_row = conn.execute(
                    "SELECT * FROM workspace_recordings WHERE id = ?",
                    (recording_id,),
                ).fetchone()
                assert rec_row is not None
                hydrated = self._hydrate_with_history(conn, rec_row)
                conn.execute("COMMIT")
                return hydrated
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to store completed transcription result.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def complete_transcription_attempt_failure(
        self,
        *,
        recording_id: str,
        attempt_id: str,
        error_code: str,
        error_message: str,
        completed_at: str,
    ) -> RecordingWithHistory:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    UPDATE recording_transcriptions
                    SET status = ?,
                        error_code = ?,
                        error_message = ?,
                        completed_at = ?
                    WHERE id = ? AND recording_id = ?
                    """,
                    (
                        TranscriptionAttemptStatus.FAILED.value,
                        error_code,
                        error_message,
                        completed_at,
                        attempt_id,
                        recording_id,
                    ),
                )
                conn.execute(
                    """
                    UPDATE workspace_recordings
                    SET status = ?,
                        last_error_code = ?,
                        last_error_message = ?,
                        updated_at = ?
                    WHERE id = ? AND status != 'delete_pending'
                    """,
                    (
                        RecordingStatus.FAILED.value,
                        error_code,
                        error_message,
                        completed_at,
                        recording_id,
                    ),
                )
                rec_row = conn.execute(
                    "SELECT * FROM workspace_recordings WHERE id = ?",
                    (recording_id,),
                ).fetchone()
                if rec_row is None:
                    raise RecordingNotFoundError()
                hydrated = self._hydrate_with_history(conn, rec_row)
                conn.execute("COMMIT")
                return hydrated
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to persist failed transcription attempt.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def mark_delete_pending(
        self,
        *,
        recording_id: str,
        user_id: str,
        updated_at: str,
    ) -> Recording:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                rec_row = conn.execute(
                    "SELECT * FROM workspace_recordings WHERE id = ? AND user_id = ?",
                    (recording_id, user_id),
                ).fetchone()
                if rec_row is None:
                    raise RecordingNotFoundError()

                current_status = RecordingStatus(str(rec_row["status"]))
                validate_can_mark_delete_pending(current_status)

                if current_status != RecordingStatus.DELETE_PENDING:
                    conn.execute(
                        """
                        UPDATE workspace_recordings
                        SET status = ?, updated_at = ?
                        WHERE id = ? AND user_id = ?
                        """,
                        (RecordingStatus.DELETE_PENDING.value, updated_at, recording_id, user_id),
                    )
                    self._cancel_active_processing_runs_in_tx(
                        conn,
                        where_clause="recording_id = ? AND user_id = ?",
                        params=(recording_id, user_id),
                        error_code="RECORDING_DELETED",
                        error_message="Recording deletion is in progress.",
                        now_iso=updated_at,
                    )
                    rec_row = conn.execute(
                        "SELECT * FROM workspace_recordings WHERE id = ?",
                        (recording_id,),
                    ).fetchone()
                    assert rec_row is not None
                conn.execute("COMMIT")
                return _row_to_recording(rec_row)
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to mark recording for deletion.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def prepare_workspace_cleanup(
        self,
        *,
        user_id: str,
        workspace_id: str,
        current_worker_instance_id: str,
        active_upload_keys: tuple[str, ...],
        updated_at: str,
    ) -> ScopedCleanupPlan:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None:
                    raise ApplicationError(
                        "Workspace not found or you do not have access to it.",
                        error_code="WORKSPACE_NOT_FOUND",
                        status_code=404,
                    )
                if str(user_row["status"]) != "active":
                    raise UserDeletionInProgressError(
                        "Workspace deletion is superseded by active user account deletion."
                    )

                ws_row = conn.execute(
                    "SELECT status FROM user_workspaces WHERE id = ? AND user_id = ?",
                    (workspace_id, user_id),
                ).fetchone()
                if ws_row is None:
                    raise ApplicationError(
                        "Workspace not found or you do not have access to it.",
                        error_code="WORKSPACE_NOT_FOUND",
                        status_code=404,
                    )

                busy_row = conn.execute(
                    """
                    SELECT 1 FROM workspace_recordings
                    WHERE workspace_id = ? AND user_id = ? AND status = 'transcribing'
                    """,
                    (workspace_id, user_id),
                ).fetchone()
                if busy_row is not None:
                    raise RecordingTranscriptionInProgressError(
                        "Cannot delete workspace while a recording transcription is in progress."
                    )

                conn.execute(
                    """
                    UPDATE user_workspaces
                    SET status = 'deleting', updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (updated_at, workspace_id, user_id),
                )
                conn.execute(
                    """
                    UPDATE workspace_recordings
                    SET status = 'delete_pending', updated_at = ?
                    WHERE workspace_id = ? AND user_id = ? AND status != 'delete_pending'
                    """,
                    (updated_at, workspace_id, user_id),
                )
                self._cancel_active_processing_runs_in_tx(
                    conn,
                    where_clause="workspace_id = ? AND user_id = ?",
                    params=(workspace_id, user_id),
                    error_code="PARENT_DELETION_IN_PROGRESS",
                    error_message="Workspace deletion is in progress.",
                    now_iso=updated_at,
                )
                pending_rows = conn.execute(
                    """
                    SELECT id, user_id, storage_key
                    FROM workspace_recordings
                    WHERE workspace_id = ? AND user_id = ? AND status = 'delete_pending'
                    ORDER BY created_at ASC
                    """,
                    (workspace_id, user_id),
                ).fetchall()
                intent_rows = conn.execute(
                    """
                    SELECT storage_key, worker_instance_id
                    FROM recording_upload_intents
                    WHERE workspace_id = ? AND user_id = ?
                    ORDER BY created_at ASC
                    """,
                    (workspace_id, user_id),
                ).fetchall()
                active_set = set(active_upload_keys)
                abandoned = tuple(
                    str(r["storage_key"])
                    for r in intent_rows
                    if str(r["worker_instance_id"]) != current_worker_instance_id
                    or str(r["storage_key"]) not in active_set
                )
                conn.execute("COMMIT")
                return ScopedCleanupPlan(
                    scope_type="workspace",
                    user_id=user_id,
                    workspace_id=workspace_id,
                    delete_pending_recordings=tuple(
                        PendingDeleteRecordingRef(
                            recording_id=str(r["id"]),
                            user_id=str(r["user_id"]),
                            storage_key=str(r["storage_key"]),
                        )
                        for r in pending_rows
                    ),
                    abandoned_upload_intents=abandoned,
                )
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to prepare workspace cleanup.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def prepare_user_cleanup(
        self,
        *,
        user_id: str,
        current_worker_instance_id: str,
        active_upload_keys: tuple[str, ...],
        updated_at: str,
    ) -> ScopedCleanupPlan:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None:
                    raise ApplicationError(
                        "User account not found.",
                        error_code="USER_NOT_FOUND",
                        status_code=404,
                    )

                busy_row = conn.execute(
                    """
                    SELECT 1 FROM workspace_recordings
                    WHERE user_id = ? AND status = 'transcribing'
                    """,
                    (user_id,),
                ).fetchone()
                if busy_row is not None:
                    raise RecordingTranscriptionInProgressError(
                        "Cannot delete user account while a recording transcription "
                        "is in progress."
                    )

                conn.execute(
                    "UPDATE users SET status = 'deleting', updated_at = ? WHERE id = ?",
                    (updated_at, user_id),
                )
                conn.execute(
                    """
                    UPDATE user_workspaces
                    SET status = 'deleting', updated_at = ?
                    WHERE user_id = ?
                    """,
                    (updated_at, user_id),
                )
                conn.execute(
                    """
                    UPDATE user_sessions
                    SET revoked_at = COALESCE(revoked_at, ?)
                    WHERE user_id = ?
                    """,
                    (updated_at, user_id),
                )
                conn.execute(
                    """
                    UPDATE workspace_recordings
                    SET status = 'delete_pending', updated_at = ?
                    WHERE user_id = ? AND status != 'delete_pending'
                    """,
                    (updated_at, user_id),
                )
                self._cancel_active_processing_runs_in_tx(
                    conn,
                    where_clause="user_id = ?",
                    params=(user_id,),
                    error_code="PARENT_DELETION_IN_PROGRESS",
                    error_message="User account deletion is in progress.",
                    now_iso=updated_at,
                )
                pending_rows = conn.execute(
                    """
                    SELECT id, user_id, storage_key
                    FROM workspace_recordings
                    WHERE user_id = ? AND status = 'delete_pending'
                    ORDER BY created_at ASC
                    """,
                    (user_id,),
                ).fetchall()
                intent_rows = conn.execute(
                    """
                    SELECT storage_key, worker_instance_id
                    FROM recording_upload_intents
                    WHERE user_id = ?
                    ORDER BY created_at ASC
                    """,
                    (user_id,),
                ).fetchall()
                active_set = set(active_upload_keys)
                abandoned = tuple(
                    str(r["storage_key"])
                    for r in intent_rows
                    if str(r["worker_instance_id"]) != current_worker_instance_id
                    or str(r["storage_key"]) not in active_set
                )
                conn.execute("COMMIT")
                return ScopedCleanupPlan(
                    scope_type="user",
                    user_id=user_id,
                    workspace_id=None,
                    delete_pending_recordings=tuple(
                        PendingDeleteRecordingRef(
                            recording_id=str(r["id"]),
                            user_id=str(r["user_id"]),
                            storage_key=str(r["storage_key"]),
                        )
                        for r in pending_rows
                    ),
                    abandoned_upload_intents=abandoned,
                )
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to prepare user account cleanup.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def is_user_deleting(self, *, user_id: str) -> bool:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    row = conn.execute(
                        "SELECT status FROM users WHERE id = ?",
                        (user_id,),
                    ).fetchone()
                    return row is None or str(row["status"]) != "active"
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to check user lifecycle state.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def finalize_delete_recording(self, *, recording_id: str, user_id: str) -> bool:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                rec_row = conn.execute(
                    "SELECT status FROM workspace_recordings WHERE id = ? AND user_id = ?",
                    (recording_id, user_id),
                ).fetchone()
                if rec_row is None:
                    conn.execute("COMMIT")
                    return False
                if str(rec_row["status"]) != RecordingStatus.DELETE_PENDING.value:
                    raise RecordingDeletionPendingError(
                        "Recording must be marked DELETE_PENDING before DB finalization."
                    )

                now_iso = datetime.now(UTC).isoformat()
                self._cancel_active_processing_runs_in_tx(
                    conn,
                    where_clause="recording_id = ? AND user_id = ?",
                    params=(recording_id, user_id),
                    error_code="RECORDING_DELETED",
                    error_message="Source recording was deleted before processing completed.",
                    now_iso=now_iso,
                    mark_recording_deleted=True,
                )
                conn.execute(
                    "DELETE FROM list_recording_links WHERE recording_id = ?",
                    (recording_id,),
                )
                conn.execute(
                    "UPDATE workspace_recordings SET latest_transcription_id = NULL WHERE id = ?",
                    (recording_id,),
                )
                cur = conn.execute(
                    "DELETE FROM workspace_recordings WHERE id = ? AND user_id = ?",
                    (recording_id, user_id),
                )
                conn.execute("COMMIT")
                return cur.rowcount > 0
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to finalize recording deletion.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def finalize_delete_workspace(
        self,
        *,
        workspace_id: str,
        user_id: str,
        require_active_user: bool,
    ) -> str:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                ws_row = conn.execute(
                    "SELECT status FROM user_workspaces WHERE id = ? AND user_id = ?",
                    (workspace_id, user_id),
                ).fetchone()
                if ws_row is None:
                    conn.execute("COMMIT")
                    return "already_deleted"

                if require_active_user:
                    user_row = conn.execute(
                        "SELECT status FROM users WHERE id = ?",
                        (user_id,),
                    ).fetchone()
                    if user_row is not None and str(user_row["status"]) == "deleting":
                        conn.execute("COMMIT")
                        return "superseded_by_user_deletion"

                if str(ws_row["status"]) != "deleting":
                    raise WorkspaceDeletionInProgressError(
                        "Workspace must be in DELETING status before finalization."
                    )

                rec_cnt = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM workspace_recordings WHERE workspace_id = ?",
                    (workspace_id,),
                ).fetchone()
                int_cnt = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM recording_upload_intents WHERE workspace_id = ?",
                    (workspace_id,),
                ).fetchone()
                if (rec_cnt is not None and int(rec_cnt["cnt"]) > 0) or (
                    int_cnt is not None and int(int_cnt["cnt"]) > 0
                ):
                    conn.execute("COMMIT")
                    return "children_remaining"

                conn.execute(
                    "DELETE FROM user_workspaces WHERE id = ? AND user_id = ?",
                    (workspace_id, user_id),
                )
                conn.execute("COMMIT")
                return "deleted"
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to finalize workspace deletion.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def finalize_delete_user(self, *, user_id: str) -> str:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None:
                    conn.execute("COMMIT")
                    return "already_deleted"
                if str(user_row["status"]) != "deleting":
                    raise UserDeletionInProgressError(
                        "User must be in DELETING status before finalization."
                    )

                ws_cnt = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_workspaces WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                rec_cnt = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM workspace_recordings WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                int_cnt = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM recording_upload_intents WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                if (
                    (ws_cnt is not None and int(ws_cnt["cnt"]) > 0)
                    or (rec_cnt is not None and int(rec_cnt["cnt"]) > 0)
                    or (int_cnt is not None and int(int_cnt["cnt"]) > 0)
                ):
                    conn.execute("COMMIT")
                    return "children_remaining"

                conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
                conn.execute("COMMIT")
                return "deleted"
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to finalize user deletion.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def create_attached_link(
        self,
        *,
        link_id: str,
        list_id: str,
        recording_id: str,
        user_id: str,
        created_at: str,
    ) -> ListRecordingLink:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None or str(user_row["status"]) != "active":
                    raise UserDeletionInProgressError()

                list_row = conn.execute(
                    """
                    SELECT l.id, l.workspace_id, w.status AS ws_status
                    FROM lists l
                    INNER JOIN user_workspaces w
                        ON w.id = l.workspace_id AND w.user_id = l.user_id
                    WHERE l.id = ? AND l.user_id = ?
                    """,
                    (list_id, user_id),
                ).fetchone()
                if list_row is None:
                    raise ListNotFoundError()
                if str(list_row["ws_status"]) != "active":
                    raise WorkspaceDeletionInProgressError()

                rec_row = conn.execute(
                    """
                    SELECT r.id, r.workspace_id, r.status, w.status AS ws_status
                    FROM workspace_recordings r
                    INNER JOIN user_workspaces w
                        ON w.id = r.workspace_id AND w.user_id = r.user_id
                    WHERE r.id = ? AND r.user_id = ?
                    """,
                    (recording_id, user_id),
                ).fetchone()
                if (
                    rec_row is None
                    or str(rec_row["status"]) == RecordingStatus.DELETE_PENDING.value
                ):
                    raise RecordingNotFoundError()
                if str(rec_row["ws_status"]) != "active":
                    raise WorkspaceDeletionInProgressError()

                if str(rec_row["workspace_id"]) != str(list_row["workspace_id"]):
                    raise RecordingLinkValidationError(
                        "Recording and list must belong to the same workspace."
                    )

                try:
                    conn.execute(
                        """
                        INSERT INTO list_recording_links (
                            id, list_id, recording_id, transcription_attempt_id,
                            revision_number, link_type, created_at
                        ) VALUES (?, ?, ?, NULL, NULL, ?, ?)
                        """,
                        (
                            link_id,
                            list_id,
                            recording_id,
                            RecordingLinkType.ATTACHED.value,
                            created_at,
                        ),
                    )
                except sqlite3.IntegrityError as exc:
                    raise RecordingLinkConflictError(
                        "Recording is already attached to this list."
                    ) from exc

                link_row = conn.execute(
                    "SELECT * FROM list_recording_links WHERE id = ?",
                    (link_id,),
                ).fetchone()
                conn.execute("COMMIT")
                assert link_row is not None
                return _row_to_link(link_row)
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to link recording to list.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def list_links_for_list(
        self,
        *,
        list_id: str,
        user_id: str,
    ) -> list[ListLinkedRecordingItem]:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    owner = conn.execute(
                        """
                        SELECT l.id
                        FROM lists l
                        INNER JOIN user_workspaces w
                            ON w.id = l.workspace_id AND w.user_id = l.user_id
                        INNER JOIN users u ON u.id = l.user_id
                        WHERE l.id = ? AND l.user_id = ?
                          AND w.status = 'active' AND u.status = 'active'
                        """,
                        (list_id, user_id),
                    ).fetchone()
                    if owner is None:
                        raise ListNotFoundError()

                    rows = conn.execute(
                        """
                        SELECT lnk.id AS lnk_id,
                               lnk.list_id AS lnk_list_id,
                               lnk.recording_id AS lnk_recording_id,
                               lnk.transcription_attempt_id AS lnk_attempt_id,
                               lnk.revision_number AS lnk_revision_number,
                               lnk.link_type AS lnk_link_type,
                               lnk.created_at AS lnk_created_at,
                               r.*,
                               rt.transcript AS latest_transcript,
                               rt.detected_language AS latest_detected_language
                        FROM list_recording_links lnk
                        INNER JOIN workspace_recordings r ON r.id = lnk.recording_id
                        LEFT JOIN recording_transcriptions rt
                            ON rt.id = r.latest_transcription_id
                        WHERE lnk.list_id = ? AND r.user_id = ?
                          AND r.status != 'delete_pending'
                        ORDER BY lnk.created_at DESC
                        """,
                        (list_id, user_id),
                    ).fetchall()
                    results: list[ListLinkedRecordingItem] = []
                    for row in rows:
                        link = ListRecordingLink(
                            id=str(row["lnk_id"]),
                            list_id=str(row["lnk_list_id"]),
                            recording_id=str(row["lnk_recording_id"]),
                            transcription_attempt_id=(
                                str(row["lnk_attempt_id"])
                                if row["lnk_attempt_id"] is not None
                                else None
                            ),
                            revision_number=(
                                int(row["lnk_revision_number"])
                                if row["lnk_revision_number"] is not None
                                else None
                            ),
                            link_type=RecordingLinkType(str(row["lnk_link_type"])),
                            created_at=str(row["lnk_created_at"]),
                        )
                        rec = _row_to_recording(row)
                        results.append(
                            ListLinkedRecordingItem(
                                link=link,
                                recording=rec,
                                latest_transcript=(
                                    str(row["latest_transcript"])
                                    if row["latest_transcript"] is not None
                                    else None
                                ),
                                latest_detected_language=(
                                    str(row["latest_detected_language"])
                                    if row["latest_detected_language"] is not None
                                    else None
                                ),
                            )
                        )
                    return results
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to list linked recordings.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def list_links_for_recording(
        self,
        *,
        recording_id: str,
        user_id: str,
    ) -> list[ListRecordingLink]:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    rows = conn.execute(
                        """
                        SELECT lnk.*
                        FROM list_recording_links lnk
                        INNER JOIN workspace_recordings r ON r.id = lnk.recording_id
                        WHERE lnk.recording_id = ? AND r.user_id = ?
                          AND r.status != 'delete_pending'
                        ORDER BY lnk.created_at DESC
                        """,
                        (recording_id, user_id),
                    ).fetchall()
                    return [_row_to_link(r) for r in rows]
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to query recording links.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def list_reconcilable_state(
        self,
        *,
        stale_upload_before_iso: str,
        current_worker_instance_id: str,
    ) -> StartupReconciliationPlan:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    attempt_rows = conn.execute(
                        """
                        SELECT id, recording_id
                        FROM recording_transcriptions
                        WHERE status = 'in_progress' AND worker_instance_id != ?
                        ORDER BY created_at ASC
                        """,
                        (current_worker_instance_id,),
                    ).fetchall()
                    pending_rows = conn.execute(
                        """
                        SELECT id, user_id, storage_key
                        FROM workspace_recordings
                        WHERE status = 'delete_pending'
                        ORDER BY created_at ASC
                        """
                    ).fetchall()
                    intent_rows = conn.execute(
                        """
                        SELECT storage_key
                        FROM recording_upload_intents
                        WHERE worker_instance_id != ? OR created_at <= ?
                        ORDER BY created_at ASC
                        """,
                        (current_worker_instance_id, stale_upload_before_iso),
                    ).fetchall()
                    del_ws_rows = conn.execute(
                        """
                        SELECT id, user_id
                        FROM user_workspaces
                        WHERE status = 'deleting'
                        ORDER BY created_at ASC
                        """
                    ).fetchall()
                    del_user_rows = conn.execute(
                        "SELECT id FROM users WHERE status = 'deleting' ORDER BY created_at ASC"
                    ).fetchall()
                    return StartupReconciliationPlan(
                        interrupted_attempts=tuple(
                            InterruptedAttemptRef(
                                recording_id=str(r["recording_id"]),
                                attempt_id=str(r["id"]),
                            )
                            for r in attempt_rows
                        ),
                        delete_pending_recordings=tuple(
                            PendingDeleteRecordingRef(
                                recording_id=str(r["id"]),
                                user_id=str(r["user_id"]),
                                storage_key=str(r["storage_key"]),
                            )
                            for r in pending_rows
                        ),
                        stale_upload_intents=tuple(str(r["storage_key"]) for r in intent_rows),
                        deleting_workspaces=tuple(
                            DeletingWorkspaceRef(
                                workspace_id=str(r["id"]),
                                user_id=str(r["user_id"]),
                            )
                            for r in del_ws_rows
                        ),
                        deleting_user_ids=tuple(str(r["id"]) for r in del_user_rows),
                    )
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to read reconcilable recording state.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def mark_interrupted_attempt_failed(
        self,
        *,
        recording_id: str,
        attempt_id: str,
        completed_at: str,
    ) -> None:
        self.complete_transcription_attempt_failure(
            recording_id=recording_id,
            attempt_id=attempt_id,
            error_code="TRANSCRIPTION_INTERRUPTED",
            error_message=(
                "Previous transcription execution was interrupted before completion. "
                "You can safely retry transcribing this recording."
            ),
            completed_at=completed_at,
        )
