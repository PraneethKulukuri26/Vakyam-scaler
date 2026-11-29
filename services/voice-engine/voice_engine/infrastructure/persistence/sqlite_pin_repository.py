"""SQLite persistence for workspace pins."""

import sqlite3
from pathlib import Path
from threading import RLock

from voice_engine.application.pins.ports import WorkspacePin
from voice_engine.core.errors import InfrastructureError
from voice_engine.infrastructure.persistence.sqlite_schema import open_sqlite_connection

_EXISTS_SQL = {
    "list": "SELECT 1 FROM lists WHERE id = ? AND workspace_id = ? AND user_id = ?",
    "form": "SELECT 1 FROM form_submissions WHERE id = ? AND workspace_id = ? AND user_id = ?",
}


class SQLitePinRepository:
    def __init__(self, *, db_path: Path, lock: "RLock | None" = None) -> None:
        self._db_path = db_path
        self._lock = lock or RLock()

    def _run(self, message: str, fn):  # type: ignore[no-untyped-def]
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                return fn(conn)
            except sqlite3.Error as exc:
                raise InfrastructureError(message, error_code="DATABASE_ERROR") from exc
            finally:
                conn.close()

    def list_pins(self, *, workspace_id: str, user_id: str) -> list[WorkspacePin]:
        def op(conn: sqlite3.Connection) -> list[WorkspacePin]:
            # Only pins whose list/form still exists: deleted items drop out automatically.
            rows = conn.execute(
                """
                SELECT p.item_type, p.item_id, p.pinned_at FROM workspace_pins p
                WHERE p.workspace_id = ? AND p.user_id = ?
                  AND (
                    (p.item_type = 'list' AND EXISTS (
                        SELECT 1 FROM lists l
                        WHERE l.id = p.item_id AND l.workspace_id = p.workspace_id))
                    OR (p.item_type = 'form' AND EXISTS (
                        SELECT 1 FROM form_submissions f
                        WHERE f.id = p.item_id AND f.workspace_id = p.workspace_id))
                  )
                ORDER BY p.pinned_at DESC
                """,
                (workspace_id, user_id),
            ).fetchall()
            return [
                WorkspacePin(str(r["item_type"]), str(r["item_id"]), str(r["pinned_at"]))
                for r in rows
            ]

        return self._run("Failed to load pins.", op)

    def item_exists(self, *, workspace_id: str, user_id: str, item_type: str, item_id: str) -> bool:
        sql = _EXISTS_SQL[item_type]
        row = self._run(
            "Failed to check item.",
            lambda conn: conn.execute(sql, (item_id, workspace_id, user_id)).fetchone(),
        )
        return row is not None

    def pin(
        self, *, workspace_id: str, user_id: str, item_type: str, item_id: str, pinned_at: str
    ) -> WorkspacePin:
        def op(conn: sqlite3.Connection) -> WorkspacePin:
            conn.execute(
                """
                INSERT INTO workspace_pins (workspace_id, user_id, item_type, item_id, pinned_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (workspace_id, item_type, item_id) DO NOTHING
                """,
                (workspace_id, user_id, item_type, item_id, pinned_at),
            )
            return WorkspacePin(item_type, item_id, pinned_at)

        return self._run("Failed to pin item.", op)

    def unpin(self, *, workspace_id: str, user_id: str, item_type: str, item_id: str) -> None:
        self._run(
            "Failed to unpin item.",
            lambda conn: conn.execute(
                "DELETE FROM workspace_pins WHERE workspace_id = ? AND user_id = ? "
                "AND item_type = ? AND item_id = ?",
                (workspace_id, user_id, item_type, item_id),
            ),
        )
