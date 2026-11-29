"""Integration tests for SQLite recordings, Migration 002, APIs, FKs, and provenance."""

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from voice_engine.core.config import Settings
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.recordings.entities import ListRevisionProvenance
from voice_engine.domain.transcription.entities import ProviderTranscript, TranscriptSegment
from voice_engine.domain.transcription.exceptions import ProviderTimeoutError
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)
from voice_engine.infrastructure.persistence.sqlite_recording_repository import (
    SQLiteRecordingRepository,
)
from voice_engine.infrastructure.persistence.sqlite_schema import _MIGRATION_001_LIST_TABLES
from voice_engine.main import create_app

from tests.audio_fixtures import build_wav_bytes

pytestmark = pytest.mark.integration


class _FakeSTTProvider:
    def __init__(
        self,
        *,
        fail_with: Exception | None = None,
        max_duration_ms: int | None = 30_000,
        supports_auto_language: bool = True,
    ) -> None:
        self.calls: list[TranscriptionOptions | None] = []
        self.fail_with = fail_with
        self._capabilities = ProviderCapabilities(
            provider_name="sarvam",
            model="saaras:v4",
            supports_auto_language=supports_auto_language,
            supports_segments=True,
            supports_vocabulary_hints=True,
            max_duration_ms=max_duration_ms,
            supported_modes=frozenset(
                {
                    TranscriptionMode.TRANSCRIBE,
                    TranscriptionMode.CODEMIX,
                    TranscriptionMode.TRANSLATE,
                }
            ),
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript:
        self.calls.append(options)
        if self.fail_with is not None:
            raise self.fail_with
        lang = (options.language if options else None) or "te-IN"
        return ProviderTranscript(
            transcript=f"బియ్యం రెండు కిలోలు ({lang})",
            detected_language=lang,
            language_confidence=0.96,
            segments=(
                TranscriptSegment(
                    text="బియ్యం రెండు కిలోలు",
                    start_ms=0,
                    end_ms=audio.duration_ms or 500,
                ),
            ),
            provider_name="sarvam",
            provider_model="saaras:v4",
            latency_ms=42,
            request_id=f"req_fake_{len(self.calls)}",
        )


def _settings(tmp_path: Path, db_name: str = "vakyam_phase2.db") -> Settings:
    return Settings(
        app_env="test",
        audio_temp_directory=tmp_path / "audio_tmp",
        recording_storage_directory=tmp_path / "recordings_durable",
        sqlite_db_path=tmp_path / db_name,
        rate_limit_enabled=False,
    )


def _register_user_and_workspace(
    client: TestClient,
    *,
    email: str,
    ws_name: str,
) -> tuple[str, str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"identifier": email, "password": "StrongPassword!123"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    user_id = reg.json()["user"]["id"]
    ws = client.post(
        "/api/v1/auth/workspaces",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": ws_name},
    )
    assert ws.status_code == 201
    return token, ws.json()["workspace"]["id"], user_id


def test_migration_001_to_002_upgrade_and_composite_fk_constraints(tmp_path: Path) -> None:
    db_path = tmp_path / "phase1_upgrade.db"

    # Simulate Phase 1 DB WITHOUT status column on users/user_workspaces and only Migration 001
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                identifier TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                onboarding_completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE user_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                revoked_at TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE user_voice_profiles (
                user_id TEXT PRIMARY KEY,
                primary_language TEXT NOT NULL,
                speaking_style TEXT NOT NULL,
                work_domain TEXT NOT NULL,
                preferred_output_goal TEXT NOT NULL,
                speaking_environments_json TEXT NOT NULL,
                secondary_languages_json TEXT NOT NULL,
                frequent_terms_json TEXT NOT NULL,
                profile_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE voice_records (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                language TEXT NOT NULL,
                transcript TEXT NOT NULL,
                duration_ms INTEGER,
                created_at TEXT NOT NULL
            );
            CREATE TABLE user_workspaces (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                name_normalized TEXT NOT NULL,
                purpose TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO users VALUES (
                'usr_p1_a', 'p1_a@example.com', 'Owner A', 'hash', 1, '2026-01-01', '2026-01-01'
            );
            INSERT INTO users VALUES (
                'usr_p1_b', 'p1_b@example.com', 'Owner B', 'hash', 1, '2026-01-01', '2026-01-01'
            );
            INSERT INTO user_workspaces VALUES (
                'ws_p1_a', 'usr_p1_a', 'Kalyan Shop', 'kalyan shop', NULL,
                '2026-01-01', '2026-01-01'
            );
            INSERT INTO user_workspaces VALUES (
                'ws_p1_b', 'usr_p1_b', 'Other Shop', 'other shop', NULL,
                '2026-01-01', '2026-01-01'
            );
            """
        )

    # Apply strict Phase 1 schema (version 1 only) & populate a Phase 1 list before upgrading to v2
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        conn.executescript(_MIGRATION_001_LIST_TABLES)
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) "
            "VALUES (1, '001_create_list_artifact_tables', '2026-01-01')"
        )
        conn.execute(
            """
            INSERT INTO lists (
                id, workspace_id, user_id, title, title_is_manual,
                description, status, current_revision, created_at, updated_at
            ) VALUES (
                'lst_p1_1', 'ws_p1_a', 'usr_p1_a', 'Existing Phase 1 List', 1,
                NULL, 'active', 1, '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO list_revisions (
                id, list_id, revision_number, actor_type, actor_id,
                summary, operations_json, snapshot_json, created_at
            ) VALUES (
                'rev_p1_1', 'lst_p1_1', 1, 'user', 'usr_p1_a',
                'Created', '[]', '{}', '2026-01-01T00:00:00+00:00'
            )
            """
        )

    rec_repo = SQLiteRecordingRepository(db_path=db_path)
    rec_repo.initialize()
    rec_repo.initialize()  # idempotent second pass

    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        migrations = conn.execute(
            "SELECT version, name FROM schema_migrations ORDER BY version"
        ).fetchall()
        assert migrations == [
            (1, "001_create_list_artifact_tables"),
            (2, "002_create_recording_and_parent_lifecycle_tables"),
        ]
        assert conn.execute("SELECT status FROM users WHERE id = 'usr_p1_a'").fetchone() == (
            "active",
        )
        assert conn.execute(
            "SELECT status FROM user_workspaces WHERE id = 'ws_p1_a'"
        ).fetchone() == ("active",)
        assert conn.execute("SELECT title FROM lists WHERE id = 'lst_p1_1'").fetchone() == (
            "Existing Phase 1 List",
        )

        # Composite (workspace_id, user_id) FK blocks mismatched user_id/workspace_id rows
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO recording_upload_intents (
                    storage_key, user_id, workspace_id, worker_instance_id, created_at
                ) VALUES ('bad_k', 'usr_p1_b', 'ws_p1_a', 'wrk_1', '2026-01-01')
                """
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO workspace_recordings (
                    id, workspace_id, user_id, original_filename, mime_type, detected_format,
                    file_size_bytes, sha256, storage_key, status, attempt_count,
                    created_at, updated_at
                ) VALUES (
                    'rec_bad', 'ws_p1_a', 'usr_p1_b', 'a.wav', 'audio/wav', 'wav',
                    100, 'aa', 'k_bad', 'uploaded', 0, '2026-01-01', '2026-01-01'
                )
                """
            )

        # Composite (transcription_attempt_id, recording_id) FK blocks cross-recording attempt link
        conn.execute(
            """
            INSERT INTO workspace_recordings (
                id, workspace_id, user_id, original_filename, mime_type, detected_format,
                file_size_bytes, sha256, storage_key, status, attempt_count,
                created_at, updated_at
            ) VALUES (
                'rec_1', 'ws_p1_a', 'usr_p1_a', 'a.wav', 'audio/wav', 'wav',
                100, 'aa', 'k_1', 'transcribed', 1, '2026-01-01', '2026-01-01'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO workspace_recordings (
                id, workspace_id, user_id, original_filename, mime_type, detected_format,
                file_size_bytes, sha256, storage_key, status, attempt_count,
                created_at, updated_at
            ) VALUES (
                'rec_2', 'ws_p1_a', 'usr_p1_a', 'b.wav', 'audio/wav', 'wav',
                100, 'bb', 'k_2', 'uploaded', 0, '2026-01-01', '2026-01-01'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO recording_transcriptions (
                id, recording_id, attempt_number, status, auto_detect_language,
                mode, include_segments, vocabulary_hints_json, worker_instance_id,
                transcription_id, created_at, completed_at
            ) VALUES (
                'att_r1', 'rec_1', 1, 'succeeded', 1, 'transcribe', 0, '[]',
                'wrk_1', 'tr_1', '2026-01-01', '2026-01-01'
            )
            """
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO list_recording_links (
                    id, list_id, recording_id, transcription_attempt_id,
                    revision_number, link_type, created_at
                ) VALUES (
                    'lnk_bad', 'lst_p1_1', 'rec_2', 'att_r1', NULL, 'attached', '2026-01-01'
                )
                """
            )


def test_recordings_api_full_lifecycle_transcribe_provenance_isolation_and_restart(
    tmp_path: Path,
) -> None:
    cfg = _settings(tmp_path)
    app = create_app(cfg)
    fake_provider = _FakeSTTProvider()
    # Swap provider on TranscriptionService inside app.state while keeping service intact
    app.state.transcription_service._provider = fake_provider
    app.state.stt_provider = fake_provider

    wav_data = build_wav_bytes(duration_seconds=0.6)

    with TestClient(app) as client:
        assert client.get("/api/v1/workspaces/ws_any/recordings").status_code == 401

        tok_a, ws_a, usr_a = _register_user_and_workspace(
            client, email="owner_rec_a@example.com", ws_name="Kalyan Stores"
        )
        tok_b, ws_b, _usr_b = _register_user_and_workspace(
            client, email="owner_rec_b@example.com", ws_name="Other Stores"
        )
        headers_a = {"Authorization": f"Bearer {tok_a}"}
        headers_b = {"Authorization": f"Bearer {tok_b}"}

        # 1. Upload valid WAV with auto_transcribe=True
        up_resp = client.post(
            f"/api/v1/workspaces/{ws_a}/recordings",
            headers=headers_a,
            files={"file": ("kalyan_order.wav", wav_data, "audio/wav")},
            data={
                "auto_transcribe": "true",
                "language": "te",
                "auto_detect_language": "false",
                "include_segments": "true",
            },
        )
        assert up_resp.status_code == 201
        body = up_resp.json()
        rec = body["recording"]
        rec_id = rec["recording_id"]
        assert rec["status"] == "transcribed"
        assert rec["attempt_count"] == 1
        assert body["latest_transcription"]["transcript"] == "బియ్యం రెండు కిలోలు (te)"
        assert body["latest_transcription"]["status"] == "succeeded"
        assert "storage_key" not in rec
        assert str(tmp_path) not in up_resp.text

        # 2. Duplicate transcribe without force=True fails cleanly with 409
        dup_resp = client.post(
            f"/api/v1/recordings/{rec_id}/transcribe",
            headers=headers_a,
            json={"language": "te", "auto_detect_language": False, "force": False},
        )
        assert dup_resp.status_code == 409
        assert dup_resp.json()["error"]["code"] == "RECORDING_ALREADY_TRANSCRIBED"

        # 3. Force retry fails on STT timeout -> attempt 2 FAILED, previous attempt 1 kept
        fake_provider.fail_with = ProviderTimeoutError("timeout")
        failed_retry = client.post(
            f"/api/v1/recordings/{rec_id}/transcribe",
            headers=headers_a,
            json={"language": "te", "auto_detect_language": False, "force": True},
        )
        assert failed_retry.status_code == 504

        detail_after_fail = client.get(f"/api/v1/recordings/{rec_id}", headers=headers_a)
        assert detail_after_fail.status_code == 200
        d_json = detail_after_fail.json()
        assert d_json["recording"]["status"] == "failed"
        assert d_json["recording"]["attempt_count"] == 2
        assert d_json["latest_transcription"]["attempt_number"] == 1
        assert [a["status"] for a in d_json["attempts"]] == ["failed", "succeeded"]

        # 4. Safe retry without re-upload succeeds -> attempt 3 becomes latest
        fake_provider.fail_with = None
        retry_ok = client.post(
            f"/api/v1/recordings/{rec_id}/transcribe",
            headers=headers_a,
            json={"language": "hi", "auto_detect_language": False},
        )
        assert retry_ok.status_code == 200
        r_ok = retry_ok.json()
        assert r_ok["recording"]["status"] == "transcribed"
        assert r_ok["recording"]["attempt_count"] == 3
        assert r_ok["latest_transcription"]["attempt_number"] == 3
        assert r_ok["latest_transcription"]["transcript"] == "బియ్యం రెండు కిలోలు (hi)"
        att_3_id = r_ok["latest_transcription"]["attempt_id"]

        # 5. Cross-user tenant isolation -> 404 everywhere
        assert client.get(f"/api/v1/recordings/{rec_id}", headers=headers_b).status_code == 404
        assert (
            client.get(f"/api/v1/workspaces/{ws_a}/recordings", headers=headers_b).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/recordings/{rec_id}/transcribe",
                headers=headers_b,
                json={"force": True},
            ).status_code
            == 404
        )
        assert client.delete(f"/api/v1/recordings/{rec_id}", headers=headers_b).status_code == 404

        # 6. Provenance: public ATTACHED OK, public CREATED_FROM/UPDATED_FROM rejected,
        # cross-workspace rejected
        list_a_resp = client.post(
            f"/api/v1/workspaces/{ws_a}/lists",
            headers=headers_a,
            json={"title": "Voice List A"},
        )
        list_a_id = list_a_resp.json()["list"]["list_id"]

        list_b_resp = client.post(
            f"/api/v1/workspaces/{ws_b}/lists",
            headers=headers_b,
            json={"title": "List B"},
        )
        list_b_id = list_b_resp.json()["list"]["list_id"]

        # User B also creates a second workspace for user A to test same-user cross-workspace reject
        ws_a2 = client.post(
            "/api/v1/auth/workspaces",
            headers=headers_a,
            json={"name": "Second Store A"},
        ).json()["workspace"]["id"]
        list_a2_id = client.post(
            f"/api/v1/workspaces/{ws_a2}/lists",
            headers=headers_a,
            json={"title": "Cross WS List"},
        ).json()["list"]["list_id"]

        for bad_payload in (
            {"link_type": "created_from", "revision_number": 1},
            {"link_type": "updated_from", "revision_number": 1},
            {"link_type": "attached", "revision_number": 1},
        ):
            forged = client.post(
                f"/api/v1/lists/{list_a_id}/recordings/{rec_id}/link",
                headers=headers_a,
                json=bad_payload,
            )
            assert forged.status_code == 422
            assert forged.json()["error"]["code"] == "PROVENANCE_TYPE_RESTRICTED"

        cross_ws = client.post(
            f"/api/v1/lists/{list_a2_id}/recordings/{rec_id}/link",
            headers=headers_a,
            json={"link_type": "attached"},
        )
        assert cross_ws.status_code == 422
        assert (
            client.get(f"/api/v1/lists/{list_b_id}/recordings", headers=headers_b).status_code
            == 200
        )

        attached_ok = client.post(
            f"/api/v1/lists/{list_a_id}/recordings/{rec_id}/link",
            headers=headers_a,
            json={"link_type": "attached"},
        )
        assert attached_ok.status_code == 201
        assert attached_ok.json()["link"]["link_type"] == "attached"

        # Internal atomic ListService provenance on creation & revision update
        created_from_list = app.state.list_service.create_list(
            workspace_id=ws_a,
            user_id=usr_a,
            title="Atomic Voice List",
            provenance=ListRevisionProvenance(
                recording_id=rec_id,
                link_type="created_from",
                transcription_attempt_id=att_3_id,
            ),
        )
        links_after = client.get(
            f"/api/v1/lists/{created_from_list.id}/recordings",
            headers=headers_a,
        )
        assert links_after.status_code == 200
        assert links_after.json()["recordings"][0]["link"]["link_type"] == "created_from"
        assert links_after.json()["recordings"][0]["link"]["revision_number"] == 1
        assert links_after.json()["recordings"][0]["link"]["transcription_attempt_id"] == att_3_id

    # 7. Restart persistence & recoverable DELETE
    restarted = create_app(cfg)
    with TestClient(restarted) as client2:
        login = client2.post(
            "/api/v1/auth/login",
            json={"identifier": "owner_rec_a@example.com", "password": "StrongPassword!123"},
        )
        tok2 = login.json()["access_token"]
        headers2 = {"Authorization": f"Bearer {tok2}"}

        listed = client2.get(f"/api/v1/workspaces/{ws_a}/recordings", headers=headers2)
        assert listed.status_code == 200
        assert len(listed.json()["recordings"]) == 1
        assert listed.json()["recordings"][0]["recording"]["recording_id"] == rec_id

        del_resp = client2.delete(f"/api/v1/recordings/{rec_id}", headers=headers2)
        assert del_resp.status_code == 200
        assert client2.get(f"/api/v1/recordings/{rec_id}", headers=headers2).status_code == 404
        assert len(list((tmp_path / "recordings_durable").rglob("*.wav"))) == 0


def test_http_recoverable_delete_pending_retry_after_storage_failure(tmp_path: Path) -> None:
    cfg = _settings(tmp_path, "rec_delete_retry.db")
    app = create_app(cfg)
    wav_data = build_wav_bytes(duration_seconds=0.5)

    with TestClient(app) as client:
        tok, ws_id, _uid = _register_user_and_workspace(
            client, email="delretry@example.com", ws_name="Retry Store"
        )
        headers = {"Authorization": f"Bearer {tok}"}
        up = client.post(
            f"/api/v1/workspaces/{ws_id}/recordings",
            headers=headers,
            files={"file": ("retry_del.wav", wav_data, "audio/wav")},
        )
        assert up.status_code == 201
        rec_id = up.json()["recording"]["recording_id"]

        # Inject transient storage failure on DELETE -> returns 503 keeping DELETE_PENDING row
        svc = app.state.recording_service
        orig_delete = svc._storage.delete
        should_fail = True

        async def _flaky_delete(key: str) -> None:
            if should_fail:
                from voice_engine.domain.recordings.exceptions import RecordingStorageError

                raise RecordingStorageError("disk busy")
            await orig_delete(key)

        svc._storage.delete = _flaky_delete  # type: ignore[method-assign]

        first_del = client.delete(f"/api/v1/recordings/{rec_id}", headers=headers)
        assert first_del.status_code == 503
        # Normal access blocked (404) while DELETE_PENDING
        assert client.get(f"/api/v1/recordings/{rec_id}", headers=headers).status_code == 404
        assert (
            client.post(
                f"/api/v1/recordings/{rec_id}/transcribe",
                headers=headers,
                json={"language": "te"},
            ).status_code
            == 409
        )

        # Retry DELETE once storage recovers -> 200 & hard deleted
        should_fail = False
        second_del = client.delete(f"/api/v1/recordings/{rec_id}", headers=headers)
        assert second_del.status_code == 200
        assert client.get(f"/api/v1/recordings/{rec_id}", headers=headers).status_code == 404
        assert len(list((tmp_path / "recordings_durable").rglob("*.wav"))) == 0
