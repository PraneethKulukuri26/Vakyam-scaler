"""SQLite persistence for the voice credit book."""

import json
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from voice_engine.core.errors import InfrastructureError
from voice_engine.domain.khata.model import Customer, CustomerSummary, Entry, KhataRun
from voice_engine.infrastructure.persistence.sqlite_schema import open_sqlite_connection


def _customer(row: sqlite3.Row) -> Customer:
    return Customer(
        id=str(row["id"]),
        workspace_id=str(row["workspace_id"]),
        name=str(row["name"]),
        phone=row["phone"],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _entry(row: sqlite3.Row) -> Entry:
    return Entry(
        id=str(row["id"]),
        workspace_id=str(row["workspace_id"]),
        customer_id=str(row["customer_id"]),
        kind=str(row["kind"]),
        amount_paise=int(row["amount_paise"]),
        description=row["description"],
        source=str(row["source"]),
        source_quote=row["source_quote"],
        run_id=row["run_id"],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        original_amount_paise=row["original_amount_paise"],
        deleted_at=row["deleted_at"],
        items=json.loads(row["items_json"] or "[]"),
        occurred_at=row["occurred_at"],
    )


def _run(row: sqlite3.Row) -> KhataRun:
    return KhataRun(
        id=str(row["id"]),
        workspace_id=str(row["workspace_id"]),
        user_id=str(row["user_id"]),
        idempotency_key=str(row["idempotency_key"]),
        input_kind=str(row["input_kind"]),
        recording_id=row["recording_id"],
        transcript=str(row["transcript"]),
        status=str(row["status"]),
        summary=str(row["summary"]),
        actions=json.loads(row["actions_json"] or "[]"),
        questions=json.loads(row["questions_json"] or "[]"),
        changes=json.loads(row["changes_json"] or "[]"),
        rejected=json.loads(row["rejected_json"] or "[]"),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class SQLiteKhataRepository:
    def __init__(self, *, db_path: Path, lock: "RLock | None" = None) -> None:
        self._db_path = db_path
        self._lock = lock or RLock()

    def _do(self, message: str, fn, *, write: bool = False):  # type: ignore[no-untyped-def]
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                if write:
                    conn.execute("BEGIN IMMEDIATE")
                result = fn(conn)
                if write:
                    conn.execute("COMMIT")
                return result
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise InfrastructureError(message, error_code="DATABASE_ERROR") from exc
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    # ------------------------------------------------------------------ reads

    def list_customers(self, *, workspace_id: str, user_id: str) -> list[CustomerSummary]:
        def op(conn: sqlite3.Connection) -> list[CustomerSummary]:
            rows = conn.execute(
                """
                SELECT c.*,
                  COALESCE(SUM(CASE WHEN e.deleted_at IS NULL AND e.kind = 'credit'
                                    THEN e.amount_paise END), 0)
                  - COALESCE(SUM(CASE WHEN e.deleted_at IS NULL AND e.kind = 'payment'
                                      THEN e.amount_paise END), 0) AS balance,
                  COUNT(CASE WHEN e.deleted_at IS NULL THEN 1 END) AS entry_count,
                  MAX(CASE WHEN e.deleted_at IS NULL THEN e.occurred_at END) AS last_entry_at,
                  MAX(CASE WHEN e.deleted_at IS NULL AND e.kind = 'payment'
                           THEN e.occurred_at END) AS last_payment_at
                FROM khata_customers c
                LEFT JOIN khata_entries e ON e.customer_id = c.id
                WHERE c.workspace_id = ? AND c.user_id = ?
                GROUP BY c.id
                ORDER BY COALESCE(last_entry_at, c.created_at) DESC
                """,
                (workspace_id, user_id),
            ).fetchall()
            return [
                CustomerSummary(
                    customer=_customer(r),
                    balance_paise=int(r["balance"]),
                    entry_count=int(r["entry_count"]),
                    last_entry_at=r["last_entry_at"],
                    last_payment_at=r["last_payment_at"],
                )
                for r in rows
            ]

        return self._do("Failed to load the credit book.", op)

    def get_customer(self, *, customer_id: str, user_id: str) -> Customer | None:
        row = self._do(
            "Failed to load customer.",
            lambda conn: conn.execute(
                "SELECT * FROM khata_customers WHERE id = ? AND user_id = ?", (customer_id, user_id)
            ).fetchone(),
        )
        return _customer(row) if row else None

    def customer_entries(self, *, customer_id: str, user_id: str) -> list[Entry]:
        rows = self._do(
            "Failed to load entries.",
            lambda conn: conn.execute(
                """
                SELECT * FROM khata_entries
                WHERE customer_id = ? AND user_id = ? AND deleted_at IS NULL
                ORDER BY occurred_at DESC, rowid DESC
                """,
                (customer_id, user_id),
            ).fetchall(),
        )
        return [_entry(r) for r in rows]

    def recent_entries(self, *, workspace_id: str, user_id: str, limit: int) -> list[Entry]:
        rows = self._do(
            "Failed to load entries.",
            lambda conn: conn.execute(
                """
                SELECT * FROM khata_entries
                WHERE workspace_id = ? AND user_id = ? AND deleted_at IS NULL
                ORDER BY occurred_at DESC, rowid DESC LIMIT ?
                """,
                (workspace_id, user_id, limit),
            ).fetchall(),
        )
        return [_entry(r) for r in rows]

    def entries_since(self, *, workspace_id: str, user_id: str, since_iso: str) -> list[Entry]:
        rows = self._do(
            "Failed to load entries.",
            lambda conn: conn.execute(
                """
                SELECT * FROM khata_entries
                WHERE workspace_id = ? AND user_id = ? AND deleted_at IS NULL AND occurred_at >= ?
                """,
                (workspace_id, user_id, since_iso),
            ).fetchall(),
        )
        return [_entry(r) for r in rows]

    def entries_between(
        self, *, workspace_id: str, user_id: str, start_iso: str, end_iso: str
    ) -> list[Entry]:
        """Entries taken in [start, end), oldest first: the day's item log."""
        rows = self._do(
            "Failed to load entries.",
            lambda conn: conn.execute(
                """
                SELECT * FROM khata_entries
                WHERE workspace_id = ? AND user_id = ? AND deleted_at IS NULL
                  AND occurred_at >= ? AND occurred_at < ?
                ORDER BY occurred_at ASC, rowid ASC
                """,
                (workspace_id, user_id, start_iso, end_iso),
            ).fetchall(),
        )
        return [_entry(r) for r in rows]

    def daily_counts(self, *, workspace_id: str, user_id: str, since_iso: str) -> list[str]:
        """occurred_at of every live entry since a moment (the service groups them by day)."""
        rows = self._do(
            "Failed to load entries.",
            lambda conn: conn.execute(
                """
                SELECT occurred_at FROM khata_entries
                WHERE workspace_id = ? AND user_id = ? AND deleted_at IS NULL AND occurred_at >= ?
                """,
                (workspace_id, user_id, since_iso),
            ).fetchall(),
        )
        return [str(r["occurred_at"]) for r in rows]

    def get_entry(self, *, entry_id: str, user_id: str) -> Entry | None:
        row = self._do(
            "Failed to load entry.",
            lambda conn: conn.execute(
                "SELECT * FROM khata_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)
            ).fetchone(),
        )
        return _entry(row) if row else None

    # ------------------------------------------------------------------ writes

    def apply_actions(
        self,
        *,
        workspace_id: str,
        user_id: str,
        run_id: str | None,
        source: str,
        actions: list[dict[str, Any]],
        now_iso: str,
    ) -> list[dict[str, Any]]:
        def op(conn: sqlite3.Connection) -> list[dict[str, Any]]:
            changes: list[dict[str, Any]] = []
            created_by_name: dict[str, str] = {}  # one new customer per spoken name per instruction

            def customer_for(action: dict[str, Any]) -> str:
                if action.get("customer_id"):
                    return str(action["customer_id"])
                name = str(action.get("new_customer_name") or "Customer").strip()[:80]
                key = name.casefold()
                if key not in created_by_name:
                    cid = f"kc_{uuid4().hex[:16]}"
                    conn.execute(
                        """
                        INSERT INTO khata_customers
                            (id, workspace_id, user_id, name, phone, created_at, updated_at)
                        VALUES (?, ?, ?, ?, NULL, ?, ?)
                        """,
                        (cid, workspace_id, user_id, name, now_iso, now_iso),
                    )
                    created_by_name[key] = cid
                    changes.append({"type": "customer_created", "customer_id": cid, "name": name})
                return created_by_name[key]

            for action in actions:
                kind = action["type"]
                if kind == "add_entry":
                    cid = customer_for(action)
                    eid = f"ke_{uuid4().hex[:16]}"
                    conn.execute(
                        """
                        INSERT INTO khata_entries (
                            id, workspace_id, user_id, customer_id, kind, amount_paise,
                            description, source, source_quote, run_id, created_at, updated_at,
                            items_json, occurred_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            eid,
                            workspace_id,
                            user_id,
                            cid,
                            action["kind"],
                            action["amount_paise"],
                            action.get("description"),
                            source,
                            action.get("quote"),
                            run_id,
                            now_iso,
                            now_iso,
                            json.dumps(action.get("items") or [], ensure_ascii=False),
                            action.get("occurred_at") or now_iso,
                        ),
                    )
                    changes.append(
                        {
                            "type": "entry_added",
                            "entry_id": eid,
                            "customer_id": cid,
                            "kind": action["kind"],
                            "amount_paise": action["amount_paise"],
                            "description": action.get("description"),
                            "items": action.get("items") or [],
                            "occurred_at": action.get("occurred_at") or now_iso,
                        }
                    )
                elif kind == "correct_entry":
                    row = conn.execute(
                        "SELECT * FROM khata_entries WHERE id = ? AND user_id = ? AND deleted_at "
                        "IS NULL",
                        (action["entry_id"], user_id),
                    ).fetchone()
                    if row is None:
                        continue
                    conn.execute(
                        """
                        UPDATE khata_entries
                        SET amount_paise = ?, updated_at = ?,
                            original_amount_paise = COALESCE(original_amount_paise, ?)
                        WHERE id = ?
                        """,
                        (action["amount_paise"], now_iso, row["amount_paise"], row["id"]),
                    )
                    changes.append(
                        {
                            "type": "entry_corrected",
                            "entry_id": row["id"],
                            "customer_id": row["customer_id"],
                            "kind": row["kind"],
                            "from_paise": int(row["amount_paise"]),
                            "amount_paise": action["amount_paise"],
                            "previous_original": row["original_amount_paise"],
                        }
                    )
                elif kind == "remove_entry":
                    row = conn.execute(
                        "SELECT * FROM khata_entries WHERE id = ? AND user_id = ? AND deleted_at "
                        "IS NULL",
                        (action["entry_id"], user_id),
                    ).fetchone()
                    if row is None:
                        continue
                    conn.execute(
                        "UPDATE khata_entries SET deleted_at = ?, updated_at = ? WHERE id = ?",
                        (now_iso, now_iso, row["id"]),
                    )
                    changes.append(
                        {
                            "type": "entry_removed",
                            "entry_id": row["id"],
                            "customer_id": row["customer_id"],
                            "kind": row["kind"],
                            "amount_paise": int(row["amount_paise"]),
                        }
                    )
                elif kind == "set_phone":
                    cid = customer_for(action)
                    old = conn.execute(
                        "SELECT phone FROM khata_customers WHERE id = ? AND user_id = ?",
                        (cid, user_id),
                    ).fetchone()
                    if old is None:
                        continue
                    conn.execute(
                        "UPDATE khata_customers SET phone = ?, updated_at = ? WHERE id = ?",
                        (action["phone"], now_iso, cid),
                    )
                    changes.append(
                        {
                            "type": "phone_set",
                            "customer_id": cid,
                            "from": old["phone"],
                            "to": action["phone"],
                        }
                    )
            return changes

        return self._do("Failed to update the credit book.", op, write=True)

    def undo_changes(self, *, user_id: str, changes: list[dict[str, Any]], now_iso: str) -> None:
        def op(conn: sqlite3.Connection) -> None:
            for change in reversed(changes):
                kind = change["type"]
                if kind == "entry_added":
                    conn.execute(
                        "UPDATE khata_entries SET deleted_at = ?, updated_at = ? WHERE id = ? AND "
                        "user_id = ?",
                        (now_iso, now_iso, change["entry_id"], user_id),
                    )
                elif kind == "entry_corrected":
                    conn.execute(
                        """
                        UPDATE khata_entries SET amount_paise = ?, original_amount_paise = ?,
                            updated_at = ?
                        WHERE id = ? AND user_id = ?
                        """,
                        (
                            change["from_paise"],
                            change.get("previous_original"),
                            now_iso,
                            change["entry_id"],
                            user_id,
                        ),
                    )
                elif kind == "entry_removed":
                    conn.execute(
                        "UPDATE khata_entries SET deleted_at = NULL, updated_at = ? WHERE id = ? "
                        "AND user_id = ?",
                        (now_iso, change["entry_id"], user_id),
                    )
                elif kind == "phone_set":
                    conn.execute(
                        "UPDATE khata_customers SET phone = ?, updated_at = ? WHERE id = ? AND "
                        "user_id = ?",
                        (change.get("from"), now_iso, change["customer_id"], user_id),
                    )
                elif kind == "customer_created":
                    live = conn.execute(
                        "SELECT COUNT(*) FROM khata_entries WHERE customer_id = ? AND deleted_at "
                        "IS NULL",
                        (change["customer_id"],),
                    ).fetchone()[0]
                    if live == 0:
                        conn.execute(
                            "DELETE FROM khata_customers WHERE id = ? AND user_id = ?",
                            (change["customer_id"], user_id),
                        )

        self._do("Failed to undo.", op, write=True)

    def update_customer(
        self, *, customer_id: str, user_id: str, name: str | None, phone: str | None, now_iso: str
    ) -> Customer:
        def op(conn: sqlite3.Connection) -> Customer:
            if name is not None:
                conn.execute(
                    "UPDATE khata_customers SET name = ?, updated_at = ? WHERE id = ? AND user_id "
                    "= ?",
                    (name, now_iso, customer_id, user_id),
                )
            if phone is not None:
                conn.execute(
                    "UPDATE khata_customers SET phone = ?, updated_at = ? WHERE id = ? AND "
                    "user_id = ?",
                    (phone or None, now_iso, customer_id, user_id),
                )
            row = conn.execute(
                "SELECT * FROM khata_customers WHERE id = ? AND user_id = ?", (customer_id, user_id)
            ).fetchone()
            return _customer(row)

        return self._do("Failed to update customer.", op, write=True)

    def delete_customer(self, *, customer_id: str, user_id: str) -> None:
        self._do(
            "Failed to delete customer.",
            lambda conn: conn.execute(
                "DELETE FROM khata_customers WHERE id = ? AND user_id = ?", (customer_id, user_id)
            ),
            write=True,
        )

    # ------------------------------------------------------------------ runs

    def save_run(self, run: KhataRun) -> KhataRun:
        def op(conn: sqlite3.Connection) -> KhataRun:
            conn.execute(
                """
                INSERT INTO khata_runs (
                    id, workspace_id, user_id, idempotency_key, input_kind, recording_id,
                    transcript, status, summary, actions_json, questions_json, changes_json,
                    rejected_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO UPDATE SET
                    status = excluded.status,
                    summary = excluded.summary,
                    actions_json = excluded.actions_json,
                    questions_json = excluded.questions_json,
                    changes_json = excluded.changes_json,
                    rejected_json = excluded.rejected_json,
                    updated_at = excluded.updated_at
                """,
                (
                    run.id,
                    run.workspace_id,
                    run.user_id,
                    run.idempotency_key,
                    run.input_kind,
                    run.recording_id,
                    run.transcript,
                    run.status,
                    run.summary,
                    json.dumps(run.actions, ensure_ascii=False),
                    json.dumps(run.questions, ensure_ascii=False),
                    json.dumps(run.changes, ensure_ascii=False),
                    json.dumps(run.rejected, ensure_ascii=False),
                    run.created_at,
                    run.updated_at,
                ),
            )
            return run

        return self._do("Failed to save the voice entry.", op, write=True)

    def get_run(self, *, run_id: str, user_id: str) -> KhataRun | None:
        row = self._do(
            "Failed to load the voice entry.",
            lambda conn: conn.execute(
                "SELECT * FROM khata_runs WHERE id = ? AND user_id = ?", (run_id, user_id)
            ).fetchone(),
        )
        return _run(row) if row else None

    def find_run(self, *, workspace_id: str, user_id: str, idempotency_key: str) -> KhataRun | None:
        row = self._do(
            "Failed to load the voice entry.",
            lambda conn: conn.execute(
                "SELECT * FROM khata_runs WHERE workspace_id = ? AND user_id = ? AND "
                "idempotency_key = ?",
                (workspace_id, user_id, idempotency_key),
            ).fetchone(),
        )
        return _run(row) if row else None

    def recent_runs(self, *, workspace_id: str, user_id: str, limit: int) -> list[KhataRun]:
        rows = self._do(
            "Failed to load voice entries.",
            lambda conn: conn.execute(
                """
                SELECT * FROM khata_runs WHERE workspace_id = ? AND user_id = ?
                ORDER BY created_at DESC, rowid DESC LIMIT ?
                """,
                (workspace_id, user_id, limit),
            ).fetchall(),
        )
        return [_run(r) for r in rows]

    # ------------------------------------------------------------------ acknowledgement links

    def active_link(self, *, customer_id: str, user_id: str) -> dict[str, Any] | None:
        row = self._do(
            "Failed to load the link.",
            lambda conn: conn.execute(
                """
                SELECT * FROM khata_share_links
                WHERE customer_id = ? AND user_id = ? AND revoked_at IS NULL
                ORDER BY created_at DESC LIMIT 1
                """,
                (customer_id, user_id),
            ).fetchone(),
        )
        return dict(row) if row else None

    def create_link(
        self, *, token: str, customer_id: str, workspace_id: str, user_id: str, now_iso: str
    ) -> dict[str, Any]:
        def op(conn: sqlite3.Connection) -> dict[str, Any]:
            conn.execute(
                """
                INSERT INTO khata_share_links
                    (token, customer_id, workspace_id, user_id, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (token, customer_id, workspace_id, user_id, now_iso),
            )
            row = conn.execute(
                "SELECT * FROM khata_share_links WHERE token = ?", (token,)
            ).fetchone()
            return dict(row)

        return self._do("Failed to create the link.", op, write=True)

    def revoke_links(self, *, customer_id: str, user_id: str, now_iso: str) -> None:
        self._do(
            "Failed to stop the link.",
            lambda conn: conn.execute(
                """
                UPDATE khata_share_links SET revoked_at = ?
                WHERE customer_id = ? AND user_id = ? AND revoked_at IS NULL
                """,
                (now_iso, customer_id, user_id),
            ),
            write=True,
        )

    def resolve_link(self, *, token: str) -> dict[str, Any] | None:
        row = self._do(
            "Failed to open the link.",
            lambda conn: conn.execute(
                "SELECT * FROM khata_share_links WHERE token = ? AND revoked_at IS NULL", (token,)
            ).fetchone(),
        )
        return dict(row) if row else None

    def record_link_view(self, *, token: str, now_iso: str) -> None:
        self._do(
            "Failed to update the link.",
            lambda conn: conn.execute(
                """
                UPDATE khata_share_links
                SET view_count = view_count + 1, last_viewed_at = ?
                WHERE token = ?
                """,
                (now_iso, token),
            ),
            write=True,
        )
