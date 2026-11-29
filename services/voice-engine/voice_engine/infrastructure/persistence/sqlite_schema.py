"""Additive, versioned SQLite schema migration runner for Vakyam domain tables."""

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from voice_engine.core.errors import InfrastructureError

_MIGRATION_001_LIST_TABLES = """
CREATE TABLE IF NOT EXISTS lists (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    title_is_manual INTEGER NOT NULL DEFAULT 1,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    current_revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES user_workspaces(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_lists_workspace_updated
    ON lists(workspace_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_lists_user_id
    ON lists(user_id);

CREATE TABLE IF NOT EXISTS list_categories (
    id TEXT PRIMARY KEY,
    list_id TEXT NOT NULL,
    name TEXT NOT NULL,
    name_normalized TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (list_id) REFERENCES lists(id) ON DELETE CASCADE,
    UNIQUE (list_id, name_normalized)
);

CREATE INDEX IF NOT EXISTS idx_list_categories_list_order
    ON list_categories(list_id, sort_order ASC, created_at ASC);

CREATE TABLE IF NOT EXISTS list_items (
    id TEXT PRIMARY KEY,
    list_id TEXT NOT NULL,
    category_id TEXT NOT NULL,
    name TEXT NOT NULL,
    original_name TEXT NOT NULL,
    name_normalized TEXT NOT NULL,
    description TEXT,
    quantity TEXT,
    unit TEXT,
    checked INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (list_id) REFERENCES lists(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES list_categories(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_list_items_list_order
    ON list_items(list_id, category_id, sort_order ASC, created_at ASC);

CREATE TABLE IF NOT EXISTS list_revisions (
    id TEXT PRIMARY KEY,
    list_id TEXT NOT NULL,
    revision_number INTEGER NOT NULL,
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    summary TEXT NOT NULL,
    operations_json TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (list_id) REFERENCES lists(id) ON DELETE CASCADE,
    UNIQUE (list_id, revision_number)
);

CREATE INDEX IF NOT EXISTS idx_list_revisions_list_rev
    ON list_revisions(list_id, revision_number DESC);
"""

_MIGRATION_002_RECORDINGS_DDL = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_status
    ON users(id, status);

CREATE INDEX IF NOT EXISTS idx_user_workspaces_status
    ON user_workspaces(user_id, status);

CREATE UNIQUE INDEX IF NOT EXISTS idx_user_workspaces_id_user
    ON user_workspaces(id, user_id);

CREATE TABLE IF NOT EXISTS recording_upload_intents (
    storage_key TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    worker_instance_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_upload_intents_user_ws
    ON recording_upload_intents(user_id, workspace_id, created_at ASC);

CREATE TABLE IF NOT EXISTS workspace_recordings (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    detected_format TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    duration_ms INTEGER,
    sample_rate INTEGER,
    channels INTEGER,
    bit_depth INTEGER,
    sha256 TEXT NOT NULL,
    storage_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (
        status IN ('uploaded', 'transcribing', 'transcribed', 'failed', 'delete_pending')
    ),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    latest_transcription_id TEXT,
    last_error_code TEXT,
    last_error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    transcribed_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE RESTRICT,
    FOREIGN KEY (latest_transcription_id, id)
        REFERENCES recording_transcriptions(id, recording_id)
);

CREATE INDEX IF NOT EXISTS idx_ws_recordings_ws_created
    ON workspace_recordings(workspace_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ws_recordings_status
    ON workspace_recordings(status, updated_at ASC);

CREATE TABLE IF NOT EXISTS recording_transcriptions (
    id TEXT PRIMARY KEY,
    recording_id TEXT NOT NULL,
    attempt_number INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('in_progress', 'succeeded', 'failed')),
    requested_language TEXT,
    auto_detect_language INTEGER NOT NULL DEFAULT 1,
    mode TEXT NOT NULL,
    include_segments INTEGER NOT NULL DEFAULT 0,
    vocabulary_hints_json TEXT NOT NULL,
    session_id TEXT,
    worker_instance_id TEXT NOT NULL,
    transcription_id TEXT,
    transcript TEXT,
    detected_language TEXT,
    language_confidence REAL,
    segments_json TEXT,
    provider_name TEXT,
    provider_model TEXT,
    provider_latency_ms INTEGER,
    processing_latency_ms INTEGER,
    audio_metadata_json TEXT,
    request_id TEXT,
    error_code TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (recording_id) REFERENCES workspace_recordings(id) ON DELETE CASCADE,
    UNIQUE (recording_id, attempt_number),
    UNIQUE (id, recording_id)
);

CREATE INDEX IF NOT EXISTS idx_rec_transcriptions_rec_attempt
    ON recording_transcriptions(recording_id, attempt_number DESC);

CREATE INDEX IF NOT EXISTS idx_rec_transcriptions_in_progress
    ON recording_transcriptions(status, worker_instance_id, created_at ASC);

CREATE TABLE IF NOT EXISTS list_recording_links (
    id TEXT PRIMARY KEY,
    list_id TEXT NOT NULL,
    recording_id TEXT NOT NULL,
    transcription_attempt_id TEXT,
    revision_number INTEGER,
    link_type TEXT NOT NULL CHECK (link_type IN ('attached', 'created_from', 'updated_from')),
    created_at TEXT NOT NULL,
    CHECK (
        (link_type = 'attached' AND revision_number IS NULL)
        OR (link_type IN ('created_from', 'updated_from') AND revision_number IS NOT NULL)
    ),
    FOREIGN KEY (list_id) REFERENCES lists(id) ON DELETE CASCADE,
    FOREIGN KEY (recording_id) REFERENCES workspace_recordings(id) ON DELETE CASCADE,
    FOREIGN KEY (list_id, revision_number)
        REFERENCES list_revisions(list_id, revision_number) ON DELETE CASCADE,
    FOREIGN KEY (transcription_attempt_id, recording_id)
        REFERENCES recording_transcriptions(id, recording_id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_links_attached_unique
    ON list_recording_links(list_id, recording_id)
    WHERE link_type = 'attached';

CREATE UNIQUE INDEX IF NOT EXISTS idx_links_revision_unique
    ON list_recording_links(list_id, recording_id, link_type, revision_number)
    WHERE revision_number IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_links_recording_id
    ON list_recording_links(recording_id);
"""

_MIGRATION_003_PROCESSING_DDL = """
CREATE TABLE IF NOT EXISTS processing_runs (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    use_case_id TEXT NOT NULL,
    retry_of_run_id TEXT,

    pinned_recording_id TEXT NOT NULL,
    pinned_transcription_attempt_id TEXT NOT NULL,
    pinned_attempt_number INTEGER NOT NULL CHECK (pinned_attempt_number >= 1),
    pinned_recording_name TEXT NOT NULL,
    pinned_transcript TEXT NOT NULL,
    pinned_detected_language TEXT,
    pinned_target_list_id TEXT,
    pinned_applied_list_id TEXT,
    pinned_applied_list_title TEXT,

    recording_id TEXT,
    transcription_attempt_id TEXT,
    target_list_id TEXT,
    applied_list_id TEXT,

    base_revision INTEGER CHECK (base_revision IS NULL OR base_revision >= 1),
    applied_revision INTEGER CHECK (applied_revision IS NULL OR applied_revision >= 1),
    status TEXT NOT NULL CHECK (
        status IN (
            'running',
            'awaiting_clarification',
            'applied',
            'no_op',
            'failed',
            'not_implemented',
            'cancelled',
            'stale',
            'expired'
        )
    ),
    worker_instance_id TEXT NOT NULL,
    execution_token INTEGER NOT NULL DEFAULT 1 CHECK (execution_token >= 1),
    idempotency_key TEXT NOT NULL,
    request_fingerprint TEXT NOT NULL,

    proposed_title TEXT,
    proposed_description TEXT,
    proposed_operations_json TEXT NOT NULL DEFAULT '[]',
    summary TEXT NOT NULL DEFAULT '',
    clarification_round INTEGER NOT NULL DEFAULT 0 CHECK (clarification_round >= 0),
    pending_clarifications_json TEXT NOT NULL DEFAULT '[]',
    clarification_history_json TEXT NOT NULL DEFAULT '[]',
    clarification_expires_at TEXT,

    llm_provider TEXT,
    llm_model TEXT,
    input_tokens INTEGER CHECK (input_tokens IS NULL OR input_tokens >= 0),
    output_tokens INTEGER CHECK (output_tokens IS NULL OR output_tokens >= 0),
    llm_latency_ms INTEGER CHECK (llm_latency_ms IS NULL OR llm_latency_ms >= 0),
    error_code TEXT,
    error_message TEXT,
    recording_deleted_at TEXT,
    list_deleted_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT,

    CHECK (
        (status IN ('running', 'awaiting_clarification') AND completed_at IS NULL)
        OR (status NOT IN ('running', 'awaiting_clarification') AND completed_at IS NOT NULL)
    ),
    CHECK (
        (status = 'awaiting_clarification' AND clarification_expires_at IS NOT NULL)
        OR (status != 'awaiting_clarification' AND clarification_expires_at IS NULL)
    ),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE CASCADE,
    FOREIGN KEY (recording_id)
        REFERENCES workspace_recordings(id) ON DELETE SET NULL,
    FOREIGN KEY (transcription_attempt_id, recording_id)
        REFERENCES recording_transcriptions(id, recording_id) ON DELETE SET NULL,
    FOREIGN KEY (target_list_id)
        REFERENCES lists(id) ON DELETE SET NULL,
    FOREIGN KEY (applied_list_id)
        REFERENCES lists(id) ON DELETE SET NULL,
    FOREIGN KEY (retry_of_run_id)
        REFERENCES processing_runs(id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_proc_runs_idempotency
    ON processing_runs(user_id, workspace_id, idempotency_key);

CREATE INDEX IF NOT EXISTS idx_proc_runs_workspace_created
    ON processing_runs(workspace_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_proc_runs_pinned_recording_created
    ON processing_runs(pinned_recording_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_proc_runs_running_worker
    ON processing_runs(status, worker_instance_id, created_at ASC)
    WHERE status = 'running';

CREATE INDEX IF NOT EXISTS idx_proc_runs_clarification_expiry
    ON processing_runs(status, clarification_expires_at ASC)
    WHERE status = 'awaiting_clarification';
"""


def _execute_ddl(conn: sqlite3.Connection, ddl: str) -> None:
    for statement in (stmt.strip() for stmt in ddl.split(";") if stmt.strip()):
        conn.execute(statement)


def _column_exists(conn: sqlite3.Connection, table_name: str, column_name: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return any(str(row["name"]) == column_name for row in rows)


def _apply_migration_002(conn: sqlite3.Connection) -> None:
    if not _column_exists(conn, "users", "status"):
        conn.execute(
            """
            ALTER TABLE users
            ADD COLUMN status TEXT NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'deleting'))
            """
        )
    if not _column_exists(conn, "user_workspaces", "status"):
        conn.execute(
            """
            ALTER TABLE user_workspaces
            ADD COLUMN status TEXT NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'deleting'))
            """
        )
    _execute_ddl(conn, _MIGRATION_002_RECORDINGS_DDL)


_MIGRATION_004_FORMS_DDL = """
CREATE TABLE IF NOT EXISTS form_submissions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    template_key TEXT NOT NULL,
    template_version INTEGER NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'submitted')),
    data_json TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    completion_pct INTEGER NOT NULL DEFAULT 0,
    issue_count INTEGER NOT NULL DEFAULT 0,
    skipped_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    submitted_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_form_submissions_workspace
    ON form_submissions(workspace_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS form_submission_revisions (
    id TEXT PRIMARY KEY,
    submission_id TEXT NOT NULL,
    revision_number INTEGER NOT NULL,
    actor_type TEXT NOT NULL CHECK (actor_type IN ('voice', 'manual', 'system')),
    summary TEXT NOT NULL,
    operations_json TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (submission_id) REFERENCES form_submissions(id) ON DELETE CASCADE,
    UNIQUE (submission_id, revision_number)
);

CREATE TABLE IF NOT EXISTS form_fill_runs (
    id TEXT PRIMARY KEY,
    submission_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    input_kind TEXT NOT NULL CHECK (input_kind IN ('voice', 'text')),
    recording_id TEXT,
    transcript TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('applied', 'no_op', 'clarify', 'failed')),
    summary TEXT NOT NULL DEFAULT '',
    operations_json TEXT NOT NULL DEFAULT '[]',
    rejected_json TEXT NOT NULL DEFAULT '[]',
    questions_json TEXT NOT NULL DEFAULT '[]',
    error_code TEXT,
    error_message TEXT,
    llm_model TEXT,
    llm_latency_ms INTEGER,
    revision_after INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (submission_id) REFERENCES form_submissions(id) ON DELETE CASCADE,
    UNIQUE (submission_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_form_fill_runs_submission
    ON form_fill_runs(submission_id, created_at DESC);

CREATE TABLE IF NOT EXISTS form_field_values (
    submission_id TEXT NOT NULL,
    path TEXT NOT NULL,
    item_id TEXT,
    field_key TEXT NOT NULL,
    value_text TEXT,
    value_num REAL,
    state TEXT NOT NULL,
    source_quote TEXT,
    confidence REAL,
    manual INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (submission_id, path),
    FOREIGN KEY (submission_id) REFERENCES form_submissions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_form_field_values_field
    ON form_field_values(field_key, value_text);
"""

_MIGRATION_005_FORM_TEMPLATES_DDL = """
CREATE TABLE IF NOT EXISTS form_templates (
    template_key TEXT NOT NULL,
    version INTEGER NOT NULL,
    user_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'published')),
    source TEXT NOT NULL CHECK (source IN ('document', 'xlsform', 'manual')),
    source_filename TEXT,
    definition_json TEXT NOT NULL,
    notes_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    published_at TEXT,
    PRIMARY KEY (template_key, version),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_form_templates_workspace
    ON form_templates(workspace_id, updated_at DESC)
"""

# Forms become a personal library usable from every workspace: the workspace a form was made in
# is kept only as its origin (no cascade), and forms can also be designed by voice.
_MIGRATION_006_FORM_LIBRARY_DDL = """
CREATE TABLE form_templates_v6 (
    template_key TEXT NOT NULL,
    version INTEGER NOT NULL,
    user_id TEXT NOT NULL,
    workspace_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('draft', 'published')),
    source TEXT NOT NULL CHECK (source IN ('document', 'xlsform', 'voice', 'manual')),
    source_filename TEXT,
    definition_json TEXT NOT NULL,
    notes_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    published_at TEXT,
    PRIMARY KEY (template_key, version),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

INSERT INTO form_templates_v6 (
    template_key, version, user_id, workspace_id, status, source, source_filename,
    definition_json, notes_json, created_at, updated_at, published_at
)
SELECT template_key, version, user_id, workspace_id, status, source, source_filename,
       definition_json, notes_json, created_at, updated_at, published_at
FROM form_templates;

DROP TABLE form_templates;

ALTER TABLE form_templates_v6 RENAME TO form_templates;

CREATE INDEX IF NOT EXISTS idx_form_templates_user
    ON form_templates(user_id, updated_at DESC)
"""

_MIGRATION_007_WORKSPACE_PINS_DDL = """
CREATE TABLE IF NOT EXISTS workspace_pins (
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    item_type TEXT NOT NULL CHECK (item_type IN ('list', 'form')),
    item_id TEXT NOT NULL,
    pinned_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, item_type, item_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE CASCADE
)
"""

# Voice credit book (udhaar khata): customers, credit/payment entries (integer paise), and the
# voice instructions that created them (kept for questions, proof, and undo).
_MIGRATION_008_KHATA_DDL = """
CREATE TABLE IF NOT EXISTS khata_customers (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    phone TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_khata_customers_workspace
    ON khata_customers(workspace_id, user_id);

CREATE TABLE IF NOT EXISTS khata_entries (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('credit', 'payment')),
    amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
    description TEXT,
    source TEXT NOT NULL CHECK (source IN ('voice', 'manual')),
    source_quote TEXT,
    run_id TEXT,
    original_amount_paise INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    FOREIGN KEY (customer_id) REFERENCES khata_customers(id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_khata_entries_customer
    ON khata_entries(customer_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_khata_entries_workspace
    ON khata_entries(workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS khata_runs (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    input_kind TEXT NOT NULL CHECK (input_kind IN ('voice', 'text')),
    recording_id TEXT,
    transcript TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('applied', 'awaiting', 'no_op', 'answered', 'failed', 'undone')
    ),
    summary TEXT NOT NULL DEFAULT '',
    actions_json TEXT NOT NULL DEFAULT '[]',
    questions_json TEXT NOT NULL DEFAULT '[]',
    changes_json TEXT NOT NULL DEFAULT '[]',
    rejected_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (workspace_id, user_id, idempotency_key),
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_khata_runs_workspace
    ON khata_runs(workspace_id, created_at DESC)
"""

# Item log: what each customer took (structured items) and when they took it, which can be
# earlier than when it was recorded ("Ramesh took rice this morning").
_MIGRATION_009_KHATA_ITEMS_DDL = """
ALTER TABLE khata_entries ADD COLUMN items_json TEXT NOT NULL DEFAULT '[]';

ALTER TABLE khata_entries ADD COLUMN occurred_at TEXT;

UPDATE khata_entries SET occurred_at = created_at WHERE occurred_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_khata_entries_occurred
    ON khata_entries(workspace_id, occurred_at DESC)
"""

# Acknowledgement links: a private read-only link per customer showing only their account.
_MIGRATION_010_KHATA_LINKS_DDL = """
CREATE TABLE IF NOT EXISTS khata_share_links (
    token TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    revoked_at TEXT,
    last_viewed_at TEXT,
    view_count INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (customer_id) REFERENCES khata_customers(id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, user_id)
        REFERENCES user_workspaces(id, user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_khata_share_links_customer
    ON khata_share_links(customer_id, revoked_at)
"""

MigrationRunner = Callable[[sqlite3.Connection], None]

MIGRATIONS: tuple[tuple[int, str, str | MigrationRunner], ...] = (
    (1, "001_create_list_artifact_tables", _MIGRATION_001_LIST_TABLES),
    (2, "002_create_recording_and_parent_lifecycle_tables", _apply_migration_002),
    (3, "003_create_processing_engine_tables", _MIGRATION_003_PROCESSING_DDL),
    (4, "004_create_form_tables", _MIGRATION_004_FORMS_DDL),
    (5, "005_create_custom_form_templates", _MIGRATION_005_FORM_TEMPLATES_DDL),
    (6, "006_form_library_and_voice_designed_forms", _MIGRATION_006_FORM_LIBRARY_DDL),
    (7, "007_workspace_pins", _MIGRATION_007_WORKSPACE_PINS_DDL),
    (8, "008_voice_credit_book", _MIGRATION_008_KHATA_DDL),
    (9, "009_credit_book_item_log", _MIGRATION_009_KHATA_ITEMS_DDL),
    (10, "010_credit_book_acknowledgement_links", _MIGRATION_010_KHATA_LINKS_DDL),
)


def open_sqlite_connection(db_path: Path) -> sqlite3.Connection:
    """Open SQLite connection with foreign-key enforcement and WAL journal mode."""
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(db_path),
            timeout=10.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn
    except OSError as exc:
        raise InfrastructureError(
            "SQLite database directory is unavailable.",
            error_code="DATABASE_UNAVAILABLE",
        ) from exc
    except sqlite3.Error as exc:
        raise InfrastructureError(
            "SQLite database connection failed.",
            error_code="DATABASE_UNAVAILABLE",
        ) from exc


def run_additive_migrations(
    conn: sqlite3.Connection,
    *,
    max_version: int | None = None,
) -> list[int]:
    """Apply unapplied versioned schema migrations transactionally without dropping data."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
        applied_versions = {int(row["version"]) for row in rows}
        newly_applied: list[int] = []

        for version, name, step in MIGRATIONS:
            if max_version is not None and version > max_version:
                continue
            if version in applied_versions:
                continue
            if callable(step):
                step(conn)
            else:
                _execute_ddl(conn, step)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (version, name, datetime.now(UTC).isoformat()),
            )
            newly_applied.append(version)

        conn.execute("COMMIT")
        return newly_applied
    except Exception:
        conn.execute("ROLLBACK")
        raise
