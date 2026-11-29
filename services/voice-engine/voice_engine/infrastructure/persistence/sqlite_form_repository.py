"""SQLite persistence for form submissions, revisions, fill runs, and the per-value index."""

import json
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from voice_engine.application.forms.ports import (
    FieldIndexRow,
    FillRunRecord,
    StoredSubmission,
    SubmissionChange,
)
from voice_engine.core.errors import InfrastructureError
from voice_engine.domain.forms.exceptions import (
    FormRevisionConflictError,
    FormSubmissionNotFoundError,
)
from voice_engine.infrastructure.persistence.sqlite_schema import open_sqlite_connection


def _row_to_submission(row: sqlite3.Row) -> StoredSubmission:
    return StoredSubmission(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        workspace_id=str(row["workspace_id"]),
        template_key=str(row["template_key"]),
        template_version=int(row["template_version"]),
        title=str(row["title"]),
        status=str(row["status"]),
        data=json.loads(row["data_json"]),
        revision=int(row["revision"]),
        completion_pct=int(row["completion_pct"]),
        issue_count=int(row["issue_count"]),
        skipped=tuple(json.loads(row["skipped_json"] or "[]")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        submitted_at=str(row["submitted_at"]) if row["submitted_at"] is not None else None,
    )


def _row_to_run(row: sqlite3.Row) -> FillRunRecord:
    return FillRunRecord(
        id=str(row["id"]),
        submission_id=str(row["submission_id"]),
        user_id=str(row["user_id"]),
        idempotency_key=str(row["idempotency_key"]),
        input_kind=str(row["input_kind"]),
        recording_id=row["recording_id"],
        transcript=str(row["transcript"]),
        status=str(row["status"]),
        summary=str(row["summary"] or ""),
        operations=json.loads(row["operations_json"] or "[]"),
        rejected=json.loads(row["rejected_json"] or "[]"),
        questions=json.loads(row["questions_json"] or "[]"),
        error_code=row["error_code"],
        error_message=row["error_message"],
        llm_model=row["llm_model"],
        llm_latency_ms=row["llm_latency_ms"],
        revision_after=row["revision_after"],
        created_at=str(row["created_at"]),
    )


class SQLiteFormRepository:
    def __init__(self, *, db_path: Path, lock: "RLock | None" = None) -> None:
        self._db_path = db_path
        self._lock = lock or RLock()

    def _connect(self) -> sqlite3.Connection:
        return open_sqlite_connection(self._db_path)

    @staticmethod
    def _db_error(message: str, exc: sqlite3.Error) -> InfrastructureError:
        return InfrastructureError(message, error_code="DATABASE_ERROR")

    @staticmethod
    def _insert_run(conn: sqlite3.Connection, run: FillRunRecord) -> None:
        conn.execute(
            """
            INSERT INTO form_fill_runs (
                id, submission_id, user_id, idempotency_key, input_kind, recording_id,
                transcript, status, summary, operations_json, rejected_json, questions_json,
                error_code, error_message, llm_model, llm_latency_ms, revision_after, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run.id,
                run.submission_id,
                run.user_id,
                run.idempotency_key,
                run.input_kind,
                run.recording_id,
                run.transcript,
                run.status,
                run.summary,
                json.dumps(run.operations, ensure_ascii=False),
                json.dumps(run.rejected, ensure_ascii=False),
                json.dumps(run.questions, ensure_ascii=False),
                run.error_code,
                run.error_message,
                run.llm_model,
                run.llm_latency_ms,
                run.revision_after,
                run.created_at,
            ),
        )

    @staticmethod
    def _replace_index(
        conn: sqlite3.Connection, submission_id: str, rows: list[FieldIndexRow]
    ) -> None:
        conn.execute("DELETE FROM form_field_values WHERE submission_id = ?", (submission_id,))
        conn.executemany(
            """
            INSERT INTO form_field_values (
                submission_id, path, item_id, field_key, value_text, value_num, state,
                source_quote, confidence, manual, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    submission_id,
                    r.path,
                    r.item_id,
                    r.field_key,
                    r.value_text,
                    r.value_num,
                    r.state,
                    r.source_quote,
                    r.confidence,
                    1 if r.manual else 0,
                    r.updated_at,
                )
                for r in rows
            ],
        )

    @staticmethod
    def _insert_revision(
        conn: sqlite3.Connection,
        *,
        submission_id: str,
        revision: int,
        actor: str,
        summary: str,
        operations: list[dict[str, Any]],
        data: dict[str, Any],
        now_iso: str,
    ) -> None:
        conn.execute(
            """
            INSERT INTO form_submission_revisions (
                id, submission_id, revision_number, actor_type, summary, operations_json,
                snapshot_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"frv_{uuid4().hex[:20]}",
                submission_id,
                revision,
                actor,
                summary[:500],
                json.dumps(operations, ensure_ascii=False),
                json.dumps(data, ensure_ascii=False),
                now_iso,
            ),
        )

    # ------------------------------------------------------------------ API

    def create_submission(
        self, submission: StoredSubmission, field_rows: list[FieldIndexRow]
    ) -> StoredSubmission:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO form_submissions (
                        id, user_id, workspace_id, template_key, template_version, title, status,
                        data_json, revision, completion_pct, issue_count, skipped_json,
                        created_at, updated_at, submitted_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        submission.id,
                        submission.user_id,
                        submission.workspace_id,
                        submission.template_key,
                        submission.template_version,
                        submission.title,
                        submission.status,
                        json.dumps(submission.data, ensure_ascii=False),
                        submission.revision,
                        submission.completion_pct,
                        submission.issue_count,
                        json.dumps(list(submission.skipped)),
                        submission.created_at,
                        submission.updated_at,
                        submission.submitted_at,
                    ),
                )
                self._insert_revision(
                    conn,
                    submission_id=submission.id,
                    revision=submission.revision,
                    actor="system",
                    summary="Form started",
                    operations=[],
                    data=submission.data,
                    now_iso=submission.created_at,
                )
                self._replace_index(conn, submission.id, field_rows)
                conn.execute("COMMIT")
                return submission
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise self._db_error("Failed to create form.", exc) from exc
            finally:
                conn.close()

    def get_submission(self, *, submission_id: str, user_id: str) -> StoredSubmission | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM form_submissions WHERE id = ? AND user_id = ?",
                    (submission_id, user_id),
                ).fetchone()
                return _row_to_submission(row) if row is not None else None
            except sqlite3.Error as exc:
                raise self._db_error("Failed to load form.", exc) from exc
            finally:
                conn.close()

    def list_submissions(self, *, workspace_id: str, user_id: str) -> list[StoredSubmission]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM form_submissions
                    WHERE workspace_id = ? AND user_id = ?
                    ORDER BY updated_at DESC
                    """,
                    (workspace_id, user_id),
                ).fetchall()
                return [_row_to_submission(r) for r in rows]
            except sqlite3.Error as exc:
                raise self._db_error("Failed to list forms.", exc) from exc
            finally:
                conn.close()

    def commit_change(
        self,
        *,
        submission_id: str,
        user_id: str,
        expected_revision: int,
        change: SubmissionChange,
        run: FillRunRecord | None,
        now_iso: str,
    ) -> StoredSubmission:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT revision, status FROM form_submissions WHERE id = ? AND user_id = ?",
                    (submission_id, user_id),
                ).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    raise FormSubmissionNotFoundError()
                actual = int(row["revision"])
                if actual != expected_revision:
                    conn.execute("ROLLBACK")
                    raise FormRevisionConflictError(expected=expected_revision, actual=actual)
                new_revision = actual + 1
                conn.execute(
                    """
                    UPDATE form_submissions
                    SET data_json = ?, revision = ?, completion_pct = ?, issue_count = ?,
                        status = COALESCE(?, status), submitted_at = COALESCE(?, submitted_at),
                        updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        json.dumps(change.data, ensure_ascii=False),
                        new_revision,
                        change.completion_pct,
                        change.issue_count,
                        change.status,
                        change.submitted_at,
                        now_iso,
                        submission_id,
                        user_id,
                    ),
                )
                self._insert_revision(
                    conn,
                    submission_id=submission_id,
                    revision=new_revision,
                    actor=change.actor,
                    summary=change.summary,
                    operations=change.operations,
                    data=change.data,
                    now_iso=now_iso,
                )
                self._replace_index(conn, submission_id, change.field_rows)
                if run is not None:
                    self._insert_run(conn, _with_revision(run, new_revision))
                updated = conn.execute(
                    "SELECT * FROM form_submissions WHERE id = ?", (submission_id,)
                ).fetchone()
                conn.execute("COMMIT")
                return _row_to_submission(updated)
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise self._db_error("Failed to save form change.", exc) from exc
            finally:
                conn.close()

    def record_run(self, run: FillRunRecord) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                self._insert_run(conn, run)
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise self._db_error("Failed to save voice entry.", exc) from exc
            finally:
                conn.close()

    def find_run(self, *, submission_id: str, idempotency_key: str) -> FillRunRecord | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM form_fill_runs WHERE submission_id = ? AND idempotency_key = ?",
                    (submission_id, idempotency_key),
                ).fetchone()
                return _row_to_run(row) if row is not None else None
            except sqlite3.Error as exc:
                raise self._db_error("Failed to load voice entry.", exc) from exc
            finally:
                conn.close()

    def latest_runs(self, *, submission_id: str, limit: int = 5) -> list[FillRunRecord]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM form_fill_runs WHERE submission_id = ?
                    ORDER BY created_at DESC LIMIT ?
                    """,
                    (submission_id, limit),
                ).fetchall()
                return [_row_to_run(r) for r in rows]
            except sqlite3.Error as exc:
                raise self._db_error("Failed to load voice entries.", exc) from exc
            finally:
                conn.close()

    def revision_snapshot(
        self, *, submission_id: str, revision_number: int
    ) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT snapshot_json FROM form_submission_revisions
                    WHERE submission_id = ? AND revision_number = ?
                    """,
                    (submission_id, revision_number),
                ).fetchone()
                return json.loads(row["snapshot_json"]) if row is not None else None
            except sqlite3.Error as exc:
                raise self._db_error("Failed to load form history.", exc) from exc
            finally:
                conn.close()

    def update_skipped(self, *, submission_id: str, user_id: str, skipped: tuple[str, ...]) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE form_submissions SET skipped_json = ? WHERE id = ? AND user_id = ?",
                    (json.dumps(list(skipped)), submission_id, user_id),
                )
            except sqlite3.Error as exc:
                raise self._db_error("Failed to save skipped questions.", exc) from exc
            finally:
                conn.close()

    def delete_submission(self, *, submission_id: str, user_id: str) -> list[str]:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                exists = conn.execute(
                    "SELECT 1 FROM form_submissions WHERE id = ? AND user_id = ?",
                    (submission_id, user_id),
                ).fetchone()
                if exists is None:
                    conn.execute("ROLLBACK")
                    raise FormSubmissionNotFoundError()
                recordings = [
                    str(r["recording_id"])
                    for r in conn.execute(
                        """
                        SELECT DISTINCT recording_id FROM form_fill_runs
                        WHERE submission_id = ? AND recording_id IS NOT NULL
                        """,
                        (submission_id,),
                    ).fetchall()
                ]
                conn.execute(
                    "DELETE FROM form_submissions WHERE id = ? AND user_id = ?",
                    (submission_id, user_id),
                )
                conn.execute("COMMIT")
                return recordings
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise self._db_error("Failed to delete form.", exc) from exc
            finally:
                conn.close()


def _with_revision(run: FillRunRecord, revision: int) -> FillRunRecord:
    from dataclasses import replace

    return replace(run, revision_after=revision)
