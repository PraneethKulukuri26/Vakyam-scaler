"""Thread-safe SQLite repository implementing UserAuthRepository."""

import json
import sqlite3
from pathlib import Path
from threading import Lock
from typing import Any

from voice_engine.application.auth.dto import (
    StoredSession,
    StoredUser,
    StoredVoiceRecord,
    StoredWorkspace,
    VoiceProfileDictionaryDTO,
)
from voice_engine.core.errors import ConflictError, InfrastructureError, UnauthorizedError


class SQLiteAuthRepository:
    """SQLite-backed storage for users, hashed sessions, voice profiles, and records."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = Lock()

    def _connect(self) -> sqlite3.Connection:
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self._db_path), timeout=10.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            return conn
        except OSError as exc:
            raise InfrastructureError(
                "Authentication database directory is unavailable.",
                error_code="DATABASE_UNAVAILABLE",
            ) from exc
        except sqlite3.Error as exc:
            raise InfrastructureError(
                "Authentication database connection failed.",
                error_code="DATABASE_UNAVAILABLE",
            ) from exc

    def initialize(self) -> None:
        """Create schema tables and indexes idempotently."""
        with self._lock:
            with self._connect() as conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id TEXT PRIMARY KEY,
                        identifier TEXT NOT NULL UNIQUE,
                        display_name TEXT NOT NULL,
                        password_hash TEXT NOT NULL,
                        onboarding_completed INTEGER NOT NULL DEFAULT 0,
                        status TEXT NOT NULL DEFAULT 'active'
                            CHECK (status IN ('active', 'deleting')),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS user_sessions (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        token_hash TEXT NOT NULL UNIQUE,
                        expires_at TEXT NOT NULL,
                        revoked_at TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    );

                    CREATE INDEX IF NOT EXISTS idx_user_sessions_token_hash
                        ON user_sessions(token_hash);

                    CREATE TABLE IF NOT EXISTS user_voice_profiles (
                        user_id TEXT PRIMARY KEY,
                        primary_language TEXT NOT NULL,
                        speaking_style TEXT NOT NULL,
                        work_domain TEXT NOT NULL,
                        preferred_output_goal TEXT NOT NULL,
                        speaking_environments_json TEXT NOT NULL,
                        secondary_languages_json TEXT NOT NULL,
                        frequent_terms_json TEXT NOT NULL,
                        profile_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS voice_records (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        title TEXT NOT NULL,
                        language TEXT NOT NULL,
                        transcript TEXT NOT NULL,
                        duration_ms INTEGER,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    );

                    CREATE INDEX IF NOT EXISTS idx_voice_records_user_created
                        ON voice_records(user_id, created_at DESC);

                    CREATE TABLE IF NOT EXISTS user_workspaces (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        name TEXT NOT NULL,
                        name_normalized TEXT NOT NULL,
                        purpose TEXT,
                        status TEXT NOT NULL DEFAULT 'active'
                            CHECK (status IN ('active', 'deleting')),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                        UNIQUE (user_id, name_normalized)
                    );

                    CREATE INDEX IF NOT EXISTS idx_user_workspaces_user_created
                        ON user_workspaces(user_id, created_at DESC);
                    """
                )

    @staticmethod
    def _row_to_user(row: sqlite3.Row, profile_row: sqlite3.Row | None) -> StoredUser:
        dictionary: VoiceProfileDictionaryDTO | None = None
        if profile_row is not None:
            raw_dict = json.loads(str(profile_row["profile_json"]))
            dictionary = VoiceProfileDictionaryDTO(
                primary_language=str(raw_dict["primary_language"]),
                secondary_languages=list(raw_dict.get("secondary_languages", [])),
                speaking_style=str(raw_dict["speaking_style"]),
                work_domain=str(raw_dict["work_domain"]),
                preferred_output_goal=str(raw_dict["preferred_output_goal"]),
                speaking_environments=list(raw_dict.get("speaking_environments", [])),
                frequent_terms=list(raw_dict.get("frequent_terms", [])),
                updated_at=str(raw_dict["updated_at"]),
            )
        return StoredUser(
            id=str(row["id"]),
            identifier=str(row["identifier"]),
            display_name=str(row["display_name"]),
            onboarding_completed=bool(row["onboarding_completed"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            dictionary=dictionary,
        )

    def _fetch_profile_row(self, conn: sqlite3.Connection, user_id: str) -> sqlite3.Row | None:
        return conn.execute(
            "SELECT * FROM user_voice_profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()

    def get_user_by_identifier(self, identifier: str) -> tuple[StoredUser, str] | None:
        with self._lock:
            try:
                with self._connect() as conn:
                    row = conn.execute(
                        "SELECT * FROM users WHERE identifier = ? AND status = 'active'",
                        (identifier,),
                    ).fetchone()
                    if row is None:
                        return None
                    profile_row = self._fetch_profile_row(conn, str(row["id"]))
                    return self._row_to_user(row, profile_row), str(row["password_hash"])
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to query user account.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def get_user_by_id(self, user_id: str) -> StoredUser | None:
        with self._lock:
            try:
                with self._connect() as conn:
                    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
                    if row is None:
                        return None
                    profile_row = self._fetch_profile_row(conn, user_id)
                    return self._row_to_user(row, profile_row)
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to load user account.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def create_user(
        self,
        *,
        user_id: str,
        identifier: str,
        display_name: str,
        password_hash: str,
        created_at: str,
    ) -> StoredUser:
        with self._lock:
            try:
                with self._connect() as conn:
                    conn.execute(
                        """
                        INSERT INTO users (
                            id, identifier, display_name, password_hash,
                            onboarding_completed, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, 0, ?, ?)
                        """,
                        (user_id, identifier, display_name, password_hash, created_at, created_at),
                    )
                return StoredUser(
                    id=user_id,
                    identifier=identifier,
                    display_name=display_name,
                    onboarding_completed=False,
                    created_at=created_at,
                    updated_at=created_at,
                    dictionary=None,
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(
                    "An account with this email or mobile number already exists.",
                    error_code="ACCOUNT_ALREADY_EXISTS",
                ) from exc
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to create user account.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def create_session(
        self,
        *,
        session_id: str,
        user_id: str,
        token_hash: str,
        expires_at: str,
        created_at: str,
    ) -> StoredSession:
        with self._lock:
            conn = self._connect()
            conn.isolation_level = None
            try:
                conn.execute("BEGIN IMMEDIATE")
                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None or str(user_row["status"]) != "active":
                    raise UnauthorizedError(
                        "Your session is invalid or has ended. Please sign in again.",
                        error_code="INVALID_SESSION",
                    )
                conn.execute(
                    """
                    INSERT INTO user_sessions (
                        id, user_id, token_hash, expires_at, revoked_at, created_at
                    ) VALUES (?, ?, ?, ?, NULL, ?)
                    """,
                    (session_id, user_id, token_hash, expires_at, created_at),
                )
                conn.execute("COMMIT")
                return StoredSession(
                    id=session_id,
                    user_id=user_id,
                    expires_at=expires_at,
                    revoked_at=None,
                )
            except UnauthorizedError:
                conn.execute("ROLLBACK")
                raise
            except sqlite3.Error as exc:
                conn.execute("ROLLBACK")
                raise InfrastructureError(
                    "Failed to create authentication session.",
                    error_code="DATABASE_ERROR",
                ) from exc
            finally:
                conn.close()

    def get_session_and_user(self, token_hash: str) -> tuple[StoredSession, StoredUser] | None:
        with self._lock:
            try:
                with self._connect() as conn:
                    ses_row = conn.execute(
                        "SELECT * FROM user_sessions WHERE token_hash = ?",
                        (token_hash,),
                    ).fetchone()
                    if ses_row is None:
                        return None
                    user_row = conn.execute(
                        "SELECT * FROM users WHERE id = ?",
                        (str(ses_row["user_id"]),),
                    ).fetchone()
                    if user_row is None:
                        return None
                    if str(user_row["status"]) != "active":
                        raise UnauthorizedError(
                            "User account deletion is currently in progress.",
                            error_code="USER_DELETION_IN_PROGRESS",
                        )
                    profile_row = self._fetch_profile_row(conn, str(user_row["id"]))
                    session = StoredSession(
                        id=str(ses_row["id"]),
                        user_id=str(ses_row["user_id"]),
                        expires_at=str(ses_row["expires_at"]),
                        revoked_at=(
                            str(ses_row["revoked_at"])
                            if ses_row["revoked_at"] is not None
                            else None
                        ),
                    )
                    return session, self._row_to_user(user_row, profile_row)
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to verify authentication session.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def revoke_session(self, token_hash: str, *, revoked_at: str) -> None:
        with self._lock:
            try:
                with self._connect() as conn:
                    conn.execute(
                        "UPDATE user_sessions SET revoked_at = ? WHERE token_hash = ?",
                        (revoked_at, token_hash),
                    )
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to revoke authentication session.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def upsert_profile_dictionary(
        self,
        *,
        user_id: str,
        display_name: str,
        dictionary: dict[str, Any],
    ) -> StoredUser:
        updated_at = str(dictionary["updated_at"])
        with self._lock:
            try:
                with self._connect() as conn:
                    conn.execute(
                        """
                        UPDATE users
                        SET display_name = ?, onboarding_completed = 1, updated_at = ?
                        WHERE id = ?
                        """,
                        (display_name, updated_at, user_id),
                    )
                    conn.execute(
                        """
                        INSERT INTO user_voice_profiles (
                            user_id, primary_language, speaking_style, work_domain,
                            preferred_output_goal, speaking_environments_json,
                            secondary_languages_json, frequent_terms_json,
                            profile_json, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET
                            primary_language = excluded.primary_language,
                            speaking_style = excluded.speaking_style,
                            work_domain = excluded.work_domain,
                            preferred_output_goal = excluded.preferred_output_goal,
                            speaking_environments_json = excluded.speaking_environments_json,
                            secondary_languages_json = excluded.secondary_languages_json,
                            frequent_terms_json = excluded.frequent_terms_json,
                            profile_json = excluded.profile_json,
                            updated_at = excluded.updated_at
                        """,
                        (
                            user_id,
                            str(dictionary["primary_language"]),
                            str(dictionary["speaking_style"]),
                            str(dictionary["work_domain"]),
                            str(dictionary["preferred_output_goal"]),
                            json.dumps(dictionary["speaking_environments"]),
                            json.dumps(dictionary["secondary_languages"]),
                            json.dumps(dictionary["frequent_terms"]),
                            json.dumps(dictionary),
                            updated_at,
                        ),
                    )
                    user_row = conn.execute(
                        "SELECT * FROM users WHERE id = ?",
                        (user_id,),
                    ).fetchone()
                    profile_row = self._fetch_profile_row(conn, user_id)
                    assert user_row is not None
                    return self._row_to_user(user_row, profile_row)
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to save voice profile dictionary.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def list_user_records(self, user_id: str) -> list[StoredVoiceRecord]:
        with self._lock:
            try:
                with self._connect() as conn:
                    rows = conn.execute(
                        """
                        SELECT id, user_id, title, language, transcript, duration_ms, created_at
                        FROM voice_records
                        WHERE user_id = ?
                        ORDER BY created_at DESC
                        """,
                        (user_id,),
                    ).fetchall()
                    return [
                        StoredVoiceRecord(
                            id=str(row["id"]),
                            user_id=str(row["user_id"]),
                            title=str(row["title"]),
                            language=str(row["language"]),
                            transcript=str(row["transcript"]),
                            duration_ms=(
                                int(row["duration_ms"]) if row["duration_ms"] is not None else None
                            ),
                            created_at=str(row["created_at"]),
                        )
                        for row in rows
                    ]
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to query user voice records.",
                    error_code="DATABASE_ERROR",
                ) from exc

    @staticmethod
    def _row_to_workspace(row: sqlite3.Row) -> StoredWorkspace:
        return StoredWorkspace(
            id=str(row["id"]),
            user_id=str(row["user_id"]),
            name=str(row["name"]),
            purpose=str(row["purpose"]) if row["purpose"] is not None else None,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def list_user_workspaces(self, user_id: str) -> list[StoredWorkspace]:
        with self._lock:
            try:
                with self._connect() as conn:
                    rows = conn.execute(
                        """
                        SELECT id, user_id, name, purpose, created_at, updated_at
                        FROM user_workspaces
                        WHERE user_id = ? AND status = 'active'
                        ORDER BY created_at DESC
                        """,
                        (user_id,),
                    ).fetchall()
                    return [self._row_to_workspace(row) for row in rows]
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to query user workspaces.",
                    error_code="DATABASE_ERROR",
                ) from exc

    def create_workspace(
        self,
        *,
        workspace_id: str,
        user_id: str,
        name: str,
        name_normalized: str,
        purpose: str | None,
        created_at: str,
    ) -> StoredWorkspace:
        with self._lock:
            conn = self._connect()
            conn.isolation_level = None
            try:
                conn.execute("BEGIN IMMEDIATE")
                user_row = conn.execute(
                    "SELECT status FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                if user_row is None or str(user_row["status"]) != "active":
                    raise ConflictError(
                        "User account deletion is currently in progress.",
                        error_code="USER_DELETION_IN_PROGRESS",
                    )
                conn.execute(
                    """
                    INSERT INTO user_workspaces (
                        id, user_id, name, name_normalized, purpose, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (
                        workspace_id,
                        user_id,
                        name,
                        name_normalized,
                        purpose,
                        created_at,
                        created_at,
                    ),
                )
                row = conn.execute(
                    "SELECT id, user_id, name, purpose, created_at, updated_at "
                    "FROM user_workspaces WHERE id = ?",
                    (workspace_id,),
                ).fetchone()
                conn.execute("COMMIT")
                assert row is not None
                return self._row_to_workspace(row)
            except ConflictError:
                conn.execute("ROLLBACK")
                raise
            except sqlite3.IntegrityError as exc:
                conn.execute("ROLLBACK")
                raise ConflictError(
                    f"You already have a workspace named '{name}'.",
                    error_code="WORKSPACE_ALREADY_EXISTS",
                ) from exc
            except sqlite3.Error as exc:
                conn.execute("ROLLBACK")
                raise InfrastructureError(
                    "Failed to create workspace.",
                    error_code="DATABASE_ERROR",
                ) from exc
            finally:
                conn.close()

    def get_workspace_for_user(
        self,
        *,
        workspace_id: str,
        user_id: str,
    ) -> StoredWorkspace | None:
        with self._lock:
            try:
                with self._connect() as conn:
                    row = conn.execute(
                        """
                        SELECT w.id, w.user_id, w.name, w.purpose, w.created_at, w.updated_at
                        FROM user_workspaces w
                        INNER JOIN users u ON u.id = w.user_id
                        WHERE w.id = ? AND w.user_id = ?
                          AND w.status = 'active' AND u.status = 'active'
                        """,
                        (workspace_id, user_id),
                    ).fetchone()
                    return self._row_to_workspace(row) if row is not None else None
            except sqlite3.Error as exc:
                raise InfrastructureError(
                    "Failed to load workspace.",
                    error_code="DATABASE_ERROR",
                ) from exc
