"""Centralized SQLite database bootstrap applying Auth tables and additive migrations."""

from __future__ import annotations

from pathlib import Path
from threading import RLock

from voice_engine.infrastructure.persistence.sqlite_auth_repository import SQLiteAuthRepository
from voice_engine.infrastructure.persistence.sqlite_schema import (
    open_sqlite_connection,
    run_additive_migrations,
)


def initialize_sqlite_database(
    db_path: Path,
    *,
    max_version: int | None = None,
    lock: RLock | None = None,
) -> list[int]:
    """Initialize base Auth/Workspace tables and run additive versioned migrations centrally."""
    guard = lock or RLock()
    with guard:
        SQLiteAuthRepository(db_path=db_path).initialize()
        conn = open_sqlite_connection(db_path)
        try:
            return run_additive_migrations(conn, max_version=max_version)
        finally:
            conn.close()
