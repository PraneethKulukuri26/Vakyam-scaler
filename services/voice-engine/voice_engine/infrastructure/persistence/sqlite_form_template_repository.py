"""SQLite persistence for workspace form templates (drafts and published versions)."""

import json
import sqlite3
from pathlib import Path
from threading import RLock

from voice_engine.application.forms.ports import StoredTemplate
from voice_engine.core.errors import InfrastructureError
from voice_engine.infrastructure.persistence.sqlite_schema import open_sqlite_connection


def _row(row: sqlite3.Row) -> StoredTemplate:
    return StoredTemplate(
        key=str(row["template_key"]),
        version=int(row["version"]),
        user_id=str(row["user_id"]),
        workspace_id=row["workspace_id"],
        status=str(row["status"]),
        source=str(row["source"]),
        source_filename=row["source_filename"],
        definition=json.loads(row["definition_json"]),
        notes=tuple(json.loads(row["notes_json"] or "[]")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        published_at=row["published_at"],
    )


class SQLiteFormTemplateRepository:
    def __init__(self, *, db_path: Path, lock: "RLock | None" = None) -> None:
        self._db_path = db_path
        self._lock = lock or RLock()

    def _run(self, message: str, fn):  # type: ignore[no-untyped-def]
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                return fn(conn)
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise InfrastructureError(message, error_code="DATABASE_ERROR") from exc
            finally:
                conn.close()

    def save(self, template: StoredTemplate) -> StoredTemplate:
        def op(conn: sqlite3.Connection) -> StoredTemplate:
            conn.execute(
                """
                INSERT INTO form_templates (
                    template_key, version, user_id, workspace_id, status, source, source_filename,
                    definition_json, notes_json, created_at, updated_at, published_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (template_key, version) DO UPDATE SET
                    status = excluded.status,
                    definition_json = excluded.definition_json,
                    notes_json = excluded.notes_json,
                    updated_at = excluded.updated_at,
                    published_at = excluded.published_at
                """,
                (
                    template.key,
                    template.version,
                    template.user_id,
                    template.workspace_id,
                    template.status,
                    template.source,
                    template.source_filename,
                    json.dumps(template.definition, ensure_ascii=False),
                    json.dumps(list(template.notes), ensure_ascii=False),
                    template.created_at,
                    template.updated_at,
                    template.published_at,
                ),
            )
            return template

        return self._run("Failed to save form template.", op)

    def get(self, *, key: str, user_id: str, version: int | None = None) -> StoredTemplate | None:
        def op(conn: sqlite3.Connection) -> StoredTemplate | None:
            if version is None:
                row = conn.execute(
                    """
                    SELECT * FROM form_templates WHERE template_key = ? AND user_id = ?
                    ORDER BY version DESC LIMIT 1
                    """,
                    (key, user_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM form_templates "
                    "WHERE template_key = ? AND user_id = ? AND version = ?",
                    (key, user_id, version),
                ).fetchone()
            return _row(row) if row is not None else None

        return self._run("Failed to load form template.", op)

    def list_for_user(self, *, user_id: str) -> list[StoredTemplate]:
        def op(conn: sqlite3.Connection) -> list[StoredTemplate]:
            rows = conn.execute(
                """
                SELECT * FROM form_templates t
                WHERE user_id = ?
                  AND version = (SELECT MAX(version) FROM form_templates x
                                 WHERE x.template_key = t.template_key)
                ORDER BY updated_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [_row(r) for r in rows]

        return self._run("Failed to list form templates.", op)

    def submission_counts(self, *, user_id: str) -> dict[str, int]:
        def op(conn: sqlite3.Connection) -> dict[str, int]:
            rows = conn.execute(
                """
                SELECT template_key, COUNT(*) AS n FROM form_submissions
                WHERE user_id = ? GROUP BY template_key
                """,
                (user_id,),
            ).fetchall()
            return {str(r["template_key"]): int(r["n"]) for r in rows}

        return self._run("Failed to count forms.", op)

    def delete(self, *, key: str, user_id: str) -> None:
        self._run(
            "Failed to delete form template.",
            lambda conn: conn.execute(
                "DELETE FROM form_templates WHERE template_key = ? AND user_id = ?", (key, user_id)
            ),
        )

    def submission_count(self, *, key: str, user_id: str) -> int:
        def op(conn: sqlite3.Connection) -> int:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM form_submissions WHERE template_key = ? AND user_id = ?",
                (key, user_id),
            ).fetchone()
            return int(row["n"])

        return self._run("Failed to count forms.", op)
