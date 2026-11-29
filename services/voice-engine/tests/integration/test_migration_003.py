"""Stage 3A migration upgrade, idempotency, and Phase 1/2 preservation tests."""

import sqlite3
from pathlib import Path

import pytest
from voice_engine.infrastructure.persistence.sqlite_auth_repository import SQLiteAuthRepository
from voice_engine.infrastructure.persistence.sqlite_list_repository import SQLiteListRepository
from voice_engine.infrastructure.persistence.sqlite_recording_repository import (
    SQLiteRecordingRepository,
)
from voice_engine.infrastructure.persistence.sqlite_schema import (
    open_sqlite_connection,
    run_additive_migrations,
)

pytestmark = pytest.mark.integration


def _seed_auth_and_workspace(
    db_path: Path, user_id: str = "usr_mig_1", ws_id: str = "ws_mig_1"
) -> None:
    auth_repo = SQLiteAuthRepository(db_path=db_path)
    auth_repo.initialize()
    auth_repo.create_user(
        user_id=user_id,
        identifier="mig@vakyam.in",
        display_name="Migration User",
        password_hash="scrypt$16384$8$1$00$00",
        created_at="2026-01-01T00:00:00+00:00",
    )
    auth_repo.create_workspace(
        workspace_id=ws_id,
        user_id=user_id,
        name="Store",
        name_normalized="store",
        purpose=None,
        created_at="2026-01-01T00:00:00+00:00",
    )


def test_upgrade_from_phase1_database_to_migration_003_and_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "phase1.db"
    _seed_auth_and_workspace(db_path)

    # Apply strictly Migration 001 (Phase 1 DB)
    conn = open_sqlite_connection(db_path)
    try:
        applied_p1 = run_additive_migrations(conn, max_version=1)
        assert applied_p1 == [1]
        conn.execute(
            """
            INSERT INTO lists (
                id, workspace_id, user_id, title, title_is_manual, description,
                status, current_revision, created_at, updated_at
            ) VALUES (
                'lst_p1', 'ws_mig_1', 'usr_mig_1', 'Pantry', 1, NULL,
                'active', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
            )
            """
        )

        # Upgrade all the way through Migration 003
        applied_up = run_additive_migrations(conn)
        assert applied_up == [2, 3, 4, 5, 6, 7, 8, 9, 10]  # 004-010 forms, pins, credit book
        assert run_additive_migrations(conn) == []  # idempotent
    finally:
        conn.close()

    with sqlite3.connect(str(db_path)) as check_conn:
        migrations = check_conn.execute(
            "SELECT version, name FROM schema_migrations ORDER BY version"
        ).fetchall()
        assert migrations == [
            (1, "001_create_list_artifact_tables"),
            (2, "002_create_recording_and_parent_lifecycle_tables"),
            (3, "003_create_processing_engine_tables"),
            (4, "004_create_form_tables"),
            (5, "005_create_custom_form_templates"),
            (6, "006_form_library_and_voice_designed_forms"),
            (7, "007_workspace_pins"),
            (8, "008_voice_credit_book"),
            (9, "009_credit_book_item_log"),
            (10, "010_credit_book_acknowledgement_links"),
        ]
        assert check_conn.execute("SELECT title FROM lists WHERE id = 'lst_p1'").fetchone() == (
            "Pantry",
        )


def test_upgrade_from_phase2_database_preserves_recordings_and_enforces_003_constraints(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "phase2.db"
    _seed_auth_and_workspace(db_path)

    # Individual Phase 2 repository only migrates up to version 2
    list_repo = SQLiteListRepository(db_path=db_path)
    list_repo.initialize()
    rec_repo = SQLiteRecordingRepository(db_path=db_path)
    rec_repo.initialize()

    with sqlite3.connect(str(db_path)) as conn:
        assert conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (2,)
        assert (
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='processing_runs'"
            ).fetchone()
            is None
        )
        conn.execute(
            """
            INSERT INTO workspace_recordings (
                id, workspace_id, user_id, original_filename, mime_type, detected_format,
                file_size_bytes, sha256, storage_key, status, attempt_count,
                created_at, updated_at
            ) VALUES (
                'rec_p2', 'ws_mig_1', 'usr_mig_1', 'clip.wav', 'audio/wav', 'wav',
                100, 'abc', 'key_1', 'transcribed', 1,
                '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
            )
            """
        )

    # Central migration to 003
    conn = open_sqlite_connection(db_path)
    try:
        assert run_additive_migrations(conn) == [
            3,
            4,
            5,
            6,
            7,
            8,
            9,
            10,
        ]  # 004-010 forms, pins, credit book
        assert run_additive_migrations(conn) == []

        # Constraint check: invalid status rejected
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO processing_runs (
                    id, user_id, workspace_id, use_case_id,
                    pinned_recording_id, pinned_transcription_attempt_id,
                    pinned_attempt_number, pinned_recording_name, pinned_transcript,
                    status, worker_instance_id, execution_token, idempotency_key,
                    request_fingerprint, created_at, updated_at, completed_at
                ) VALUES (
                    'run_bad', 'usr_mig_1', 'ws_mig_1', 'CREATE_LIST',
                    'rec_p2', 'rta_1', 1, 'clip.wav', 'milk',
                    'bogus', 'wrk_1', 1, 'k_1', 'fp_1',
                    '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL
                )
                """
            )
        # Existing recording still intact
        rec_row = conn.execute(
            "SELECT original_filename FROM workspace_recordings WHERE id = 'rec_p2'"
        ).fetchone()
        assert rec_row is not None and str(rec_row["original_filename"]) == "clip.wav"
    finally:
        conn.close()
