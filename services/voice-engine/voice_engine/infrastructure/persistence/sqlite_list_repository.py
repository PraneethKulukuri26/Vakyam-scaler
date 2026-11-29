"""Thread-safe SQLite repository implementing ListRepository."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from voice_engine.application.lists.exporter import workspace_list_to_canonical_dict
from voice_engine.core.errors import ApplicationError, InfrastructureError
from voice_engine.domain.lists.entities import (
    ListActorType,
    ListCategory,
    ListItem,
    ListRevision,
    ListStatus,
    WorkspaceList,
    casefold_key,
    format_decimal_quantity,
    parse_decimal_quantity,
)
from voice_engine.domain.lists.exceptions import (
    DuplicateCategoryError,
    ListCategoryNotFoundError,
    ListItemNotFoundError,
    ListNotFoundError,
    ListRevisionNotFoundError,
    RevisionConflictError,
)
from voice_engine.domain.lists.operations import (
    AddCategoryOp,
    AddItemOp,
    ListOperation,
    MoveItemOp,
    RemoveCategoryOp,
    RemoveItemOp,
    RenameCategoryOp,
    RenameListOp,
    UpdateDescriptionOp,
    UpdateItemOp,
    serialize_operation,
)
from voice_engine.domain.recordings.entities import ListRevisionProvenance
from voice_engine.domain.recordings.exceptions import (
    RecordingLinkConflictError,
    RecordingLinkValidationError,
    RecordingNotFoundError,
    UserDeletionInProgressError,
    WorkspaceDeletionInProgressError,
)
from voice_engine.infrastructure.persistence.sqlite_schema import (
    open_sqlite_connection,
    run_additive_migrations,
)


def _snapshot_to_workspace_list(
    raw: dict[str, Any],
    *,
    user_id: str,
) -> WorkspaceList:
    categories: list[ListCategory] = []
    for raw_cat in raw.get("categories", []):
        cat_id = str(raw_cat["category_id"])
        cat_name = str(raw_cat["name"])
        items: list[ListItem] = []
        for raw_item in raw_cat.get("items", []):
            item_name = str(raw_item["name"])
            orig_name = str(raw_item.get("original_name") or item_name)
            items.append(
                ListItem(
                    id=str(raw_item["item_id"]),
                    list_id=str(raw["list_id"]),
                    category_id=cat_id,
                    name=item_name,
                    original_name=orig_name,
                    normalized_name=casefold_key(item_name),
                    description=raw_item.get("description"),
                    quantity=parse_decimal_quantity(raw_item.get("quantity")),
                    unit=raw_item.get("unit"),
                    checked=bool(raw_item.get("checked", False)),
                    sort_order=int(raw_item.get("sort_order", 0)),
                    created_at=str(raw.get("created_at", "")),
                    updated_at=str(raw.get("updated_at", "")),
                )
            )
        categories.append(
            ListCategory(
                id=cat_id,
                list_id=str(raw["list_id"]),
                name=cat_name,
                normalized_name=casefold_key(cat_name),
                sort_order=int(raw_cat.get("sort_order", 0)),
                items=tuple(items),
                created_at=str(raw.get("created_at", "")),
                updated_at=str(raw.get("updated_at", "")),
            )
        )
    return WorkspaceList(
        id=str(raw["list_id"]),
        workspace_id=str(raw["workspace_id"]),
        user_id=user_id,
        title=str(raw["title"]),
        title_is_manual=bool(raw.get("title_is_manual", True)),
        description=raw.get("description"),
        status=ListStatus(str(raw.get("status", ListStatus.ACTIVE.value))),
        current_revision=int(raw["revision"]),
        categories=tuple(categories),
        created_at=str(raw["created_at"]),
        updated_at=str(raw["updated_at"]),
    )


class SQLiteListRepository:
    """SQLite persistence adapter with atomic multi-operation updates and revision snapshots."""

    def __init__(self, db_path: Path, *, lock: RLock | None = None) -> None:
        self._db_path = db_path
        self._lock = lock or RLock()

    def initialize(self) -> None:
        """Apply additive schema migrations for list tables."""
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    run_additive_migrations(conn, max_version=2)
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to initialize SQLite list schema.",
                    error_code="DATABASE_ERROR",
                ) from exc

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

    def _hydrate_list(self, conn: sqlite3.Connection, list_row: sqlite3.Row) -> WorkspaceList:
        list_id = str(list_row["id"])
        cat_rows = conn.execute(
            """
            SELECT id, list_id, name, name_normalized, sort_order, created_at, updated_at
            FROM list_categories
            WHERE list_id = ?
            ORDER BY sort_order ASC, created_at ASC
            """,
            (list_id,),
        ).fetchall()

        item_rows = conn.execute(
            """
            SELECT id, list_id, category_id, name, original_name, name_normalized,
                   description, quantity, unit, checked, sort_order, created_at, updated_at
            FROM list_items
            WHERE list_id = ?
            ORDER BY sort_order ASC, created_at ASC
            """,
            (list_id,),
        ).fetchall()

        items_by_cat: dict[str, list[ListItem]] = {}
        for row in item_rows:
            cat_id = str(row["category_id"])
            items_by_cat.setdefault(cat_id, []).append(
                ListItem(
                    id=str(row["id"]),
                    list_id=str(row["list_id"]),
                    category_id=cat_id,
                    name=str(row["name"]),
                    original_name=str(row["original_name"]),
                    normalized_name=str(row["name_normalized"]),
                    description=str(row["description"]) if row["description"] is not None else None,
                    quantity=parse_decimal_quantity(row["quantity"]),
                    unit=str(row["unit"]) if row["unit"] is not None else None,
                    checked=bool(row["checked"]),
                    sort_order=int(row["sort_order"]),
                    created_at=str(row["created_at"]),
                    updated_at=str(row["updated_at"]),
                )
            )

        categories = tuple(
            ListCategory(
                id=str(cat["id"]),
                list_id=list_id,
                name=str(cat["name"]),
                normalized_name=str(cat["name_normalized"]),
                sort_order=int(cat["sort_order"]),
                items=tuple(items_by_cat.get(str(cat["id"]), [])),
                created_at=str(cat["created_at"]),
                updated_at=str(cat["updated_at"]),
            )
            for cat in cat_rows
        )

        return WorkspaceList(
            id=list_id,
            workspace_id=str(list_row["workspace_id"]),
            user_id=str(list_row["user_id"]),
            title=str(list_row["title"]),
            title_is_manual=bool(list_row["title_is_manual"]),
            description=(
                str(list_row["description"]) if list_row["description"] is not None else None
            ),
            status=ListStatus(str(list_row["status"])),
            current_revision=int(list_row["current_revision"]),
            categories=categories,
            created_at=str(list_row["created_at"]),
            updated_at=str(list_row["updated_at"]),
        )

    def _get_or_create_category(
        self,
        conn: sqlite3.Connection,
        *,
        list_id: str,
        category_name: str,
        now_iso: str,
    ) -> str:
        norm = casefold_key(category_name)
        existing = conn.execute(
            "SELECT id FROM list_categories WHERE list_id = ? AND name_normalized = ?",
            (list_id, norm),
        ).fetchone()
        if existing is not None:
            return str(existing["id"])

        order_row = conn.execute(
            "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next_order "
            "FROM list_categories WHERE list_id = ?",
            (list_id,),
        ).fetchone()
        next_order = int(order_row["next_order"]) if order_row is not None else 0
        cat_id = f"cat_{uuid4().hex[:20]}"
        conn.execute(
            """
            INSERT INTO list_categories (
                id, list_id, name, name_normalized, sort_order, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (cat_id, list_id, category_name, norm, next_order, now_iso, now_iso),
        )
        return cat_id

    def _apply_op_in_tx(
        self,
        conn: sqlite3.Connection,
        *,
        list_id: str,
        op: ListOperation,
        now_iso: str,
    ) -> None:
        if isinstance(op, AddCategoryOp):
            norm = casefold_key(op.name)
            dup = conn.execute(
                "SELECT id FROM list_categories WHERE list_id = ? AND name_normalized = ?",
                (list_id, norm),
            ).fetchone()
            if dup is not None:
                raise DuplicateCategoryError(op.name)
            self._get_or_create_category(
                conn,
                list_id=list_id,
                category_name=op.name,
                now_iso=now_iso,
            )
            return

        if isinstance(op, RenameCategoryOp):
            target = conn.execute(
                "SELECT id FROM list_categories WHERE id = ? AND list_id = ?",
                (op.category_id, list_id),
            ).fetchone()
            if target is None:
                raise ListCategoryNotFoundError()
            norm = casefold_key(op.new_name)
            dup = conn.execute(
                (
                    "SELECT id FROM list_categories "
                    "WHERE list_id = ? AND name_normalized = ? AND id != ?"
                ),
                (list_id, norm, op.category_id),
            ).fetchone()
            if dup is not None:
                raise DuplicateCategoryError(op.new_name)
            conn.execute(
                """
                UPDATE list_categories
                SET name = ?, name_normalized = ?, updated_at = ?
                WHERE id = ? AND list_id = ?
                """,
                (op.new_name, norm, now_iso, op.category_id, list_id),
            )
            return

        if isinstance(op, RemoveCategoryOp):
            cur = conn.execute(
                "DELETE FROM list_categories WHERE id = ? AND list_id = ?",
                (op.category_id, list_id),
            )
            if cur.rowcount == 0:
                raise ListCategoryNotFoundError()
            return

        if isinstance(op, AddItemOp):
            cat_id = self._get_or_create_category(
                conn,
                list_id=list_id,
                category_name=op.category_name,
                now_iso=now_iso,
            )
            order_row = conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next_order "
                "FROM list_items WHERE list_id = ? AND category_id = ?",
                (list_id, cat_id),
            ).fetchone()
            next_order = int(order_row["next_order"]) if order_row is not None else 0
            conn.execute(
                """
                INSERT INTO list_items (
                    id, list_id, category_id, name, original_name, name_normalized,
                    description, quantity, unit, checked, sort_order, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"itm_{uuid4().hex[:20]}",
                    list_id,
                    cat_id,
                    op.name,
                    op.original_name,
                    casefold_key(op.name),
                    op.description,
                    format_decimal_quantity(op.quantity),
                    op.unit,
                    1 if op.checked else 0,
                    next_order,
                    now_iso,
                    now_iso,
                ),
            )
            return

        if isinstance(op, UpdateItemOp):
            row = conn.execute(
                "SELECT * FROM list_items WHERE id = ? AND list_id = ?",
                (op.item_id, list_id),
            ).fetchone()
            if row is None:
                raise ListItemNotFoundError()
            new_name = op.name if op.name is not None else str(row["name"])
            new_orig = (
                op.original_name if op.original_name is not None else str(row["original_name"])
            )
            new_desc = op.description if op.description is not None else row["description"]
            new_qty = (
                None
                if op.clear_quantity
                else (
                    format_decimal_quantity(op.quantity)
                    if op.quantity is not None
                    else row["quantity"]
                )
            )
            new_unit = None if op.clear_unit else (op.unit if op.unit is not None else row["unit"])
            new_checked = (
                (1 if op.checked else 0) if op.checked is not None else int(row["checked"])
            )
            conn.execute(
                """
                UPDATE list_items
                SET name = ?, original_name = ?, name_normalized = ?,
                    description = ?, quantity = ?, unit = ?, checked = ?, updated_at = ?
                WHERE id = ? AND list_id = ?
                """,
                (
                    new_name,
                    new_orig,
                    casefold_key(new_name),
                    new_desc,
                    new_qty,
                    new_unit,
                    new_checked,
                    now_iso,
                    op.item_id,
                    list_id,
                ),
            )
            return

        if isinstance(op, RemoveItemOp):
            cur = conn.execute(
                "DELETE FROM list_items WHERE id = ? AND list_id = ?",
                (op.item_id, list_id),
            )
            if cur.rowcount == 0:
                raise ListItemNotFoundError()
            return

        if isinstance(op, MoveItemOp):
            row = conn.execute(
                "SELECT id FROM list_items WHERE id = ? AND list_id = ?",
                (op.item_id, list_id),
            ).fetchone()
            if row is None:
                raise ListItemNotFoundError()
            target_cat_id = self._get_or_create_category(
                conn,
                list_id=list_id,
                category_name=op.target_category_name,
                now_iso=now_iso,
            )
            order_row = conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next_order "
                "FROM list_items WHERE list_id = ? AND category_id = ?",
                (list_id, target_cat_id),
            ).fetchone()
            next_order = int(order_row["next_order"]) if order_row is not None else 0
            conn.execute(
                """
                UPDATE list_items
                SET category_id = ?, sort_order = ?, updated_at = ?
                WHERE id = ? AND list_id = ?
                """,
                (target_cat_id, next_order, now_iso, op.item_id, list_id),
            )
            return

        if isinstance(op, RenameListOp):
            conn.execute(
                """
                UPDATE lists
                SET title = ?, title_is_manual = ?, updated_at = ?
                WHERE id = ?
                """,
                (op.new_title, 1 if op.is_manual else 0, now_iso, list_id),
            )
            return

        if isinstance(op, UpdateDescriptionOp):
            conn.execute(
                "UPDATE lists SET description = ?, updated_at = ? WHERE id = ?",
                (op.description, now_iso, list_id),
            )

    def _record_revision(
        self,
        conn: sqlite3.Connection,
        *,
        workspace_list: WorkspaceList,
        actor_type: ListActorType,
        actor_id: str,
        summary: str,
        operations: tuple[ListOperation, ...],
        created_at: str,
    ) -> None:
        snapshot_json = json.dumps(
            workspace_list_to_canonical_dict(workspace_list),
            ensure_ascii=False,
        )
        ops_json = json.dumps(
            [serialize_operation(op) for op in operations],
            ensure_ascii=False,
        )
        conn.execute(
            """
            INSERT INTO list_revisions (
                id, list_id, revision_number, actor_type, actor_id,
                summary, operations_json, snapshot_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"rev_{uuid4().hex[:20]}",
                workspace_list.id,
                workspace_list.current_revision,
                actor_type.value,
                actor_id,
                summary,
                ops_json,
                snapshot_json,
                created_at,
            ),
        )

    def list_workspace_lists(self, *, workspace_id: str, user_id: str) -> list[WorkspaceList]:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    rows = conn.execute(
                        """
                        SELECT * FROM lists
                        WHERE workspace_id = ? AND user_id = ?
                        ORDER BY updated_at DESC
                        """,
                        (workspace_id, user_id),
                    ).fetchall()
                    return [self._hydrate_list(conn, row) for row in rows]
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to query workspace lists.",
                    error_code="DATABASE_ERROR",
                ) from exc

    @staticmethod
    def _record_provenance_in_tx(
        conn: sqlite3.Connection,
        *,
        list_id: str,
        workspace_id: str,
        user_id: str,
        revision_number: int,
        provenance: ListRevisionProvenance,
        created_at: str,
    ) -> None:
        rec_row = conn.execute(
            """
            SELECT id, workspace_id, user_id, status
            FROM workspace_recordings
            WHERE id = ? AND user_id = ?
            """,
            (provenance.recording_id, user_id),
        ).fetchone()
        if rec_row is None or str(rec_row["status"]) == "delete_pending":
            raise RecordingNotFoundError()
        if str(rec_row["workspace_id"]) != workspace_id:
            raise RecordingLinkValidationError(
                "Recording and list must belong to the same workspace."
            )
        if provenance.transcription_attempt_id is not None:
            att_row = conn.execute(
                """
                SELECT status FROM recording_transcriptions
                WHERE id = ? AND recording_id = ?
                """,
                (provenance.transcription_attempt_id, provenance.recording_id),
            ).fetchone()
            if att_row is None or str(att_row["status"]) != "succeeded":
                raise RecordingLinkValidationError(
                    "Provenance transcription_attempt_id must belong to the recording "
                    "and have succeeded."
                )
        try:
            conn.execute(
                """
                INSERT INTO list_recording_links (
                    id, list_id, recording_id, transcription_attempt_id,
                    revision_number, link_type, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"lrl_{uuid4().hex[:20]}",
                    list_id,
                    provenance.recording_id,
                    provenance.transcription_attempt_id,
                    revision_number,
                    provenance.link_type,
                    created_at,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise RecordingLinkConflictError(
                "Provenance link already exists for this list revision."
            ) from exc

    def create_list_in_tx(
        self,
        conn: sqlite3.Connection,
        *,
        list_id: str,
        workspace_id: str,
        user_id: str,
        title: str,
        title_is_manual: bool,
        description: str | None,
        initial_operations: tuple[ListOperation, ...],
        summary: str,
        actor_type: ListActorType,
        actor_id: str,
        created_at: str,
        provenance: ListRevisionProvenance | None = None,
    ) -> WorkspaceList:
        """Create a list, items, v1 revision, and provenance inside an open BEGIN IMMEDIATE tx."""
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
            INSERT INTO lists (
                id, workspace_id, user_id, title, title_is_manual,
                description, status, current_revision, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                list_id,
                workspace_id,
                user_id,
                title,
                1 if title_is_manual else 0,
                description,
                ListStatus.ACTIVE.value,
                1,
                created_at,
                created_at,
            ),
        )
        for op in initial_operations:
            self._apply_op_in_tx(conn, list_id=list_id, op=op, now_iso=created_at)

        list_row = conn.execute("SELECT * FROM lists WHERE id = ?", (list_id,)).fetchone()
        assert list_row is not None
        hydrated = self._hydrate_list(conn, list_row)
        self._record_revision(
            conn,
            workspace_list=hydrated,
            actor_type=actor_type,
            actor_id=actor_id,
            summary=summary,
            operations=initial_operations,
            created_at=created_at,
        )
        if provenance is not None:
            self._record_provenance_in_tx(
                conn,
                list_id=list_id,
                workspace_id=workspace_id,
                user_id=user_id,
                revision_number=1,
                provenance=provenance,
                created_at=created_at,
            )
        return hydrated

    def create_list(
        self,
        *,
        list_id: str,
        workspace_id: str,
        user_id: str,
        title: str,
        title_is_manual: bool,
        description: str | None,
        initial_operations: tuple[ListOperation, ...],
        summary: str,
        actor_type: ListActorType,
        actor_id: str,
        created_at: str,
        provenance: ListRevisionProvenance | None = None,
    ) -> WorkspaceList:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                hydrated = self.create_list_in_tx(
                    conn,
                    list_id=list_id,
                    workspace_id=workspace_id,
                    user_id=user_id,
                    title=title,
                    title_is_manual=title_is_manual,
                    description=description,
                    initial_operations=initial_operations,
                    summary=summary,
                    actor_type=actor_type,
                    actor_id=actor_id,
                    created_at=created_at,
                    provenance=provenance,
                )
                conn.execute("COMMIT")
                return hydrated
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to create workspace list.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def get_list_for_user(self, *, list_id: str, user_id: str) -> WorkspaceList | None:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    row = conn.execute(
                        "SELECT * FROM lists WHERE id = ? AND user_id = ?",
                        (list_id, user_id),
                    ).fetchone()
                    return self._hydrate_list(conn, row) if row is not None else None
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to load workspace list.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def apply_operations_in_tx(
        self,
        conn: sqlite3.Connection,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        operations: tuple[ListOperation, ...],
        actor_type: ListActorType,
        actor_id: str,
        summary: str,
        applied_at: str,
        provenance: ListRevisionProvenance | None = None,
    ) -> WorkspaceList:
        """Apply operations, increment revision, and record provenance inside an open tx."""
        row = conn.execute(
            "SELECT * FROM lists WHERE id = ? AND user_id = ?",
            (list_id, user_id),
        ).fetchone()
        if row is None:
            raise ListNotFoundError()

        actual_rev = int(row["current_revision"])
        if actual_rev != expected_revision:
            raise RevisionConflictError(
                expected_revision=expected_revision,
                actual_revision=actual_rev,
            )

        for op in operations:
            self._apply_op_in_tx(conn, list_id=list_id, op=op, now_iso=applied_at)

        next_rev = actual_rev + 1
        conn.execute(
            "UPDATE lists SET current_revision = ?, updated_at = ? WHERE id = ?",
            (next_rev, applied_at, list_id),
        )
        updated_row = conn.execute(
            "SELECT * FROM lists WHERE id = ?",
            (list_id,),
        ).fetchone()
        assert updated_row is not None
        hydrated = self._hydrate_list(conn, updated_row)
        self._record_revision(
            conn,
            workspace_list=hydrated,
            actor_type=actor_type,
            actor_id=actor_id,
            summary=summary,
            operations=operations,
            created_at=applied_at,
        )
        if provenance is not None:
            self._record_provenance_in_tx(
                conn,
                list_id=list_id,
                workspace_id=str(row["workspace_id"]),
                user_id=user_id,
                revision_number=next_rev,
                provenance=provenance,
                created_at=applied_at,
            )
        return hydrated

    def apply_operations(
        self,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        operations: tuple[ListOperation, ...],
        actor_type: ListActorType,
        actor_id: str,
        summary: str,
        applied_at: str,
        provenance: ListRevisionProvenance | None = None,
    ) -> WorkspaceList:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                hydrated = self.apply_operations_in_tx(
                    conn,
                    list_id=list_id,
                    user_id=user_id,
                    expected_revision=expected_revision,
                    operations=operations,
                    actor_type=actor_type,
                    actor_id=actor_id,
                    summary=summary,
                    applied_at=applied_at,
                    provenance=provenance,
                )
                conn.execute("COMMIT")
                return hydrated
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to update workspace list.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def list_revisions(self, *, list_id: str, user_id: str) -> list[ListRevision]:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    owner = conn.execute(
                        "SELECT id FROM lists WHERE id = ? AND user_id = ?",
                        (list_id, user_id),
                    ).fetchone()
                    if owner is None:
                        return []
                    rows = conn.execute(
                        """
                        SELECT * FROM list_revisions
                        WHERE list_id = ?
                        ORDER BY revision_number DESC
                        """,
                        (list_id,),
                    ).fetchall()
                    return [
                        ListRevision(
                            id=str(row["id"]),
                            list_id=str(row["list_id"]),
                            revision_number=int(row["revision_number"]),
                            actor_type=ListActorType(str(row["actor_type"])),
                            actor_id=str(row["actor_id"]),
                            summary=str(row["summary"]),
                            operations_json=str(row["operations_json"]),
                            snapshot=_snapshot_to_workspace_list(
                                json.loads(str(row["snapshot_json"])),
                                user_id=user_id,
                            ),
                            created_at=str(row["created_at"]),
                        )
                        for row in rows
                    ]
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to query list revisions.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def get_revision_for_user(
        self,
        *,
        list_id: str,
        revision_id: str,
        user_id: str,
    ) -> ListRevision | None:
        with self._lock:
            try:
                conn = open_sqlite_connection(self._db_path)
                try:
                    row = conn.execute(
                        """
                        SELECT r.* FROM list_revisions r
                        INNER JOIN lists l ON l.id = r.list_id
                        WHERE r.id = ? AND r.list_id = ? AND l.user_id = ?
                        """,
                        (revision_id, list_id, user_id),
                    ).fetchone()
                    if row is None:
                        return None
                    return ListRevision(
                        id=str(row["id"]),
                        list_id=str(row["list_id"]),
                        revision_number=int(row["revision_number"]),
                        actor_type=ListActorType(str(row["actor_type"])),
                        actor_id=str(row["actor_id"]),
                        summary=str(row["summary"]),
                        operations_json=str(row["operations_json"]),
                        snapshot=_snapshot_to_workspace_list(
                            json.loads(str(row["snapshot_json"])),
                            user_id=user_id,
                        ),
                        created_at=str(row["created_at"]),
                    )
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to fetch list revision.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def restore_revision(
        self,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        target_revision_id: str,
        actor_id: str,
        restored_at: str,
    ) -> WorkspaceList:
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                list_row = conn.execute(
                    "SELECT * FROM lists WHERE id = ? AND user_id = ?",
                    (list_id, user_id),
                ).fetchone()
                if list_row is None:
                    raise ListNotFoundError()

                actual_rev = int(list_row["current_revision"])
                if actual_rev != expected_revision:
                    raise RevisionConflictError(
                        expected_revision=expected_revision,
                        actual_revision=actual_rev,
                    )

                rev_row = conn.execute(
                    "SELECT * FROM list_revisions WHERE id = ? AND list_id = ?",
                    (target_revision_id, list_id),
                ).fetchone()
                if rev_row is None:
                    raise ListRevisionNotFoundError()

                snap = _snapshot_to_workspace_list(
                    json.loads(str(rev_row["snapshot_json"])),
                    user_id=user_id,
                )
                target_num = int(rev_row["revision_number"])
                next_rev = actual_rev + 1

                conn.execute("DELETE FROM list_items WHERE list_id = ?", (list_id,))
                conn.execute("DELETE FROM list_categories WHERE list_id = ?", (list_id,))
                conn.execute(
                    """
                    UPDATE lists
                    SET title = ?, title_is_manual = ?, description = ?,
                        status = ?, current_revision = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        snap.title,
                        1 if snap.title_is_manual else 0,
                        snap.description,
                        snap.status.value,
                        next_rev,
                        restored_at,
                        list_id,
                    ),
                )

                for cat in snap.categories:
                    conn.execute(
                        """
                        INSERT INTO list_categories (
                            id, list_id, name, name_normalized, sort_order, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            cat.id,
                            list_id,
                            cat.name,
                            cat.normalized_name,
                            cat.sort_order,
                            cat.created_at or restored_at,
                            restored_at,
                        ),
                    )
                    for item in cat.items:
                        conn.execute(
                            """
                            INSERT INTO list_items (
                                id, list_id, category_id, name, original_name, name_normalized,
                                description, quantity, unit, checked, sort_order,
                                created_at, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                item.id,
                                list_id,
                                cat.id,
                                item.name,
                                item.original_name,
                                item.normalized_name,
                                item.description,
                                format_decimal_quantity(item.quantity),
                                item.unit,
                                1 if item.checked else 0,
                                item.sort_order,
                                item.created_at or restored_at,
                                restored_at,
                            ),
                        )

                restored_row = conn.execute(
                    "SELECT * FROM lists WHERE id = ?",
                    (list_id,),
                ).fetchone()
                assert restored_row is not None
                hydrated = self._hydrate_list(conn, restored_row)
                self._record_revision(
                    conn,
                    workspace_list=hydrated,
                    actor_type=ListActorType.RESTORE,
                    actor_id=actor_id,
                    summary=f"Restored list state from revision v{target_num}",
                    operations=(),
                    created_at=restored_at,
                )
                conn.execute("COMMIT")
                return hydrated
            except Exception as exc:
                conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise InfrastructureError(
                        "Failed to restore list revision.",
                        error_code="DATABASE_ERROR",
                    ) from exc
                raise
            finally:
                conn.close()

    def delete_list(self, *, list_id: str, user_id: str) -> bool:
        now_iso = datetime.now(UTC).isoformat()
        with self._lock:
            conn = open_sqlite_connection(self._db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                target_exists = conn.execute(
                    "SELECT 1 FROM lists WHERE id = ? AND user_id = ?",
                    (list_id, user_id),
                ).fetchone()
                if target_exists is not None:
                    has_proc = conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='processing_runs'"
                    ).fetchone()
                    if has_proc is not None:
                        conn.execute(
                            """
                            UPDATE processing_runs
                            SET status = CASE
                                    WHEN target_list_id = ?
                                         AND status IN ('running', 'awaiting_clarification')
                                    THEN 'stale'
                                    ELSE status
                                END,
                                execution_token = CASE
                                    WHEN target_list_id = ?
                                         AND status IN ('running', 'awaiting_clarification')
                                    THEN execution_token + 1
                                    ELSE execution_token
                                END,
                                clarification_expires_at = CASE
                                    WHEN target_list_id = ?
                                         AND status IN ('running', 'awaiting_clarification')
                                    THEN NULL
                                    ELSE clarification_expires_at
                                END,
                                error_code = CASE
                                    WHEN target_list_id = ?
                                         AND status IN ('running', 'awaiting_clarification')
                                    THEN 'LIST_DELETED'
                                    ELSE error_code
                                END,
                                error_message = CASE
                                    WHEN target_list_id = ?
                                         AND status IN ('running', 'awaiting_clarification')
                                    THEN 'Target list was deleted before processing completed.'
                                    ELSE error_message
                                END,
                                completed_at = CASE
                                    WHEN target_list_id = ?
                                         AND status IN ('running', 'awaiting_clarification')
                                    THEN ?
                                    ELSE completed_at
                                END,
                                updated_at = CASE
                                    WHEN target_list_id = ?
                                         AND status IN ('running', 'awaiting_clarification')
                                    THEN ?
                                    ELSE updated_at
                                END,
                                list_deleted_at = COALESCE(list_deleted_at, ?)
                            WHERE user_id = ? AND (target_list_id = ? OR applied_list_id = ?)
                            """,
                            (
                                list_id,
                                list_id,
                                list_id,
                                list_id,
                                list_id,
                                list_id,
                                now_iso,
                                list_id,
                                now_iso,
                                now_iso,
                                user_id,
                                list_id,
                                list_id,
                            ),
                        )
                cur = conn.execute(
                    "DELETE FROM lists WHERE id = ? AND user_id = ?",
                    (list_id, user_id),
                )
                conn.execute("COMMIT")
                return cur.rowcount > 0
            except sqlite3.Error as exc:
                conn.execute("ROLLBACK")
                raise InfrastructureError(
                    "Failed to delete list.",
                    error_code="DATABASE_ERROR",
                ) from exc
            finally:
                conn.close()
