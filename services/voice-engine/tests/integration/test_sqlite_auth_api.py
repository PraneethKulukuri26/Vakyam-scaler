"""Integration tests for real SQLite-backed user authentication and voice profile dictionary."""

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from voice_engine.core.config import Settings
from voice_engine.core.errors import UnauthorizedError
from voice_engine.infrastructure.persistence.sqlite_recording_repository import (
    SQLiteRecordingRepository,
)
from voice_engine.main import create_app


def _auth_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        audio_temp_directory=tmp_path / "audio",
        sqlite_db_path=tmp_path / "vakyam_test.db",
        auth_enabled=False,
        rate_limit_enabled=False,
    )


def test_real_sqlite_identify_register_login_profile_records_and_logout(tmp_path: Path) -> None:
    app = create_app(_auth_settings(tmp_path))

    with TestClient(app) as client:
        # 1. Invalid email/phone rejected cleanly with 422
        bad_id = client.post("/api/v1/auth/identify", json={"identifier": "ab"})
        assert bad_id.status_code == 422
        assert bad_id.json()["error"]["code"] == "INVALID_IDENTIFIER"

        # 2. Unregistered valid email returns registered=False (no harsh 404 "account not found")
        ident = client.post("/api/v1/auth/identify", json={"identifier": "  Meena@Example.com "})
        assert ident.status_code == 200
        assert ident.json() == {
            "success": True,
            "normalized_identifier": "meena@example.com",
            "registered": False,
        }

        # 3. Weak password rejected with 422 WEAK_PASSWORD
        weak = client.post(
            "/api/v1/auth/register",
            json={"identifier": "meena@example.com", "password": "short"},
        )
        assert weak.status_code == 422
        assert weak.json()["error"]["code"] == "WEAK_PASSWORD"

        # 4. Real registration creates SQLite user + hashed session token
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "identifier": "meena@example.com",
                "password": "StrongPassword!123",
                "display_name": "Meena Devi",
            },
        )
        assert reg.status_code == 201
        reg_body = reg.json()
        assert reg_body["user"]["identifier"] == "meena@example.com"
        assert reg_body["user"]["display_name"] == "Meena Devi"
        assert reg_body["user"]["onboarding_completed"] is False
        assert "password_hash" not in reg.text
        token = reg_body["access_token"]

        # 5. Duplicate registration returns 409 ACCOUNT_ALREADY_EXISTS
        dup = client.post(
            "/api/v1/auth/register",
            json={"identifier": "MEENA@example.com", "password": "AnotherPassword!123"},
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "ACCOUNT_ALREADY_EXISTS"

        # 6. Identify now reports registered=True
        ident_after = client.post("/api/v1/auth/identify", json={"identifier": "meena@example.com"})
        assert ident_after.json()["registered"] is True

        # 7. Save onboarding dictionary (with multi-select speaking_environments)
        bad_profile = client.put(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "display_name": "Meena",
                "dictionary": {
                    "primary_language": "hi",
                    "secondary_languages": ["en"],
                    "speaking_style": "everyday_codemix",
                    "work_domain": "automotive_workshop",
                    "preferred_output_goal": "clean_notes",
                    "speaking_environments": [],
                    "frequent_terms": [],
                },
            },
        )
        assert bad_profile.status_code == 422

        saved = client.put(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "display_name": "Meena",
                "dictionary": {
                    "primary_language": "hi",
                    "secondary_languages": ["en", "hi"],
                    "speaking_style": "everyday_codemix",
                    "work_domain": "automotive_workshop",
                    "preferred_output_goal": "clean_notes",
                    "speaking_environments": ["shop_floor_counter", "outdoor_field"],
                    "frequent_terms": ["Brake", "Vijayawada", "Brake"],
                },
            },
        )
        assert saved.status_code == 200
        saved_user = saved.json()["user"]
        assert saved_user["onboarding_completed"] is True
        assert saved_user["dictionary"]["primary_language"] == "hi"
        assert saved_user["dictionary"]["secondary_languages"] == ["en"]
        assert saved_user["dictionary"]["speaking_environments"] == [
            "shop_floor_counter",
            "outdoor_field",
        ]
        assert saved_user["dictionary"]["frequent_terms"] == ["Brake", "Vijayawada"]

        # 8. Records endpoint queries SQLite cleanly (empty initially)
        recs = client.get("/api/v1/auth/records", headers={"Authorization": f"Bearer {token}"})
        assert recs.status_code == 200
        assert recs.json() == {"success": True, "records": []}

        # 9. Wrong password on login fails with 401 INVALID_CREDENTIALS
        wrong_pw = client.post(
            "/api/v1/auth/login",
            json={"identifier": "meena@example.com", "password": "WrongPassword!999"},
        )
        assert wrong_pw.status_code == 401
        assert wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

        # 10. Logout revokes token in SQLite -> /me returns 401 SESSION_REVOKED
        assert (
            client.post(
                "/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"}
            ).status_code
            == 200
        )
        revoked_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert revoked_me.status_code == 401
        assert revoked_me.json()["error"]["code"] == "SESSION_REVOKED"

    # 11. Persistence across simulated app/process restart + phone login
    app_restarted = create_app(_auth_settings(tmp_path))
    with TestClient(app_restarted) as client2:
        login_ok = client2.post(
            "/api/v1/auth/login",
            json={"identifier": "meena@example.com", "password": "StrongPassword!123"},
        )
        assert login_ok.status_code == 200
        body = login_ok.json()
        assert body["user"]["onboarding_completed"] is True
        assert body["user"]["dictionary"]["work_domain"] == "automotive_workshop"

        # Mobile phone registration works too
        phone_reg = client2.post(
            "/api/v1/auth/register",
            json={"identifier": "+91 98765-43210", "password": "MobilePass!123"},
        )
        assert phone_reg.status_code == 201
        assert phone_reg.json()["user"]["identifier"] == "+919876543210"
        phone_token = phone_reg.json()["access_token"]

        # 12. Workspaces: empty initially -> validation -> create -> duplicate conflict -> isolation
        meena_token = body["access_token"]
        empty_ws = client2.get(
            "/api/v1/auth/workspaces",
            headers={"Authorization": f"Bearer {meena_token}"},
        )
        assert empty_ws.status_code == 200
        assert empty_ws.json()["workspaces"] == []

        bad_ws = client2.post(
            "/api/v1/auth/workspaces",
            headers={"Authorization": f"Bearer {meena_token}"},
            json={"name": "A"},
        )
        assert bad_ws.status_code == 422
        assert bad_ws.json()["error"]["code"] == "INVALID_WORKSPACE_NAME"

        created_ws = client2.post(
            "/api/v1/auth/workspaces",
            headers={"Authorization": f"Bearer {meena_token}"},
            json={"name": "  Kalyan Store  "},
        )
        assert created_ws.status_code == 201
        ws_data = created_ws.json()["workspace"]
        assert ws_data["name"] == "Kalyan Store"
        assert ws_data["purpose"] is None

        dup_ws = client2.post(
            "/api/v1/auth/workspaces",
            headers={"Authorization": f"Bearer {meena_token}"},
            json={"name": "kalyan store"},
        )
        assert dup_ws.status_code == 409
        assert dup_ws.json()["error"]["code"] == "WORKSPACE_ALREADY_EXISTS"

        listed_ws = client2.get(
            "/api/v1/auth/workspaces",
            headers={"Authorization": f"Bearer {meena_token}"},
        )
        assert listed_ws.status_code == 200
        assert [w["name"] for w in listed_ws.json()["workspaces"]] == ["Kalyan Store"]

        get_ws = client2.get(
            f"/api/v1/auth/workspaces/{ws_data['id']}",
            headers={"Authorization": f"Bearer {meena_token}"},
        )
        assert get_ws.status_code == 200
        assert get_ws.json()["workspace"]["id"] == ws_data["id"]

        # Cross-user isolation: phone user cannot read or open Meena's workspace
        other_list = client2.get(
            "/api/v1/auth/workspaces",
            headers={"Authorization": f"Bearer {phone_token}"},
        )
        assert other_list.status_code == 200
        assert other_list.json()["workspaces"] == []

        forbidden_get = client2.get(
            f"/api/v1/auth/workspaces/{ws_data['id']}",
            headers={"Authorization": f"Bearer {phone_token}"},
        )
        assert forbidden_get.status_code == 404
        assert forbidden_get.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"


def test_deleting_user_cannot_login_or_create_session_while_active_user_succeeds(
    tmp_path: Path,
) -> None:
    cfg = _auth_settings(tmp_path)
    app = create_app(cfg)

    with TestClient(app) as client:
        reg_active = client.post(
            "/api/v1/auth/register",
            json={"identifier": "active_user@example.com", "password": "StrongPassword!123"},
        )
        assert reg_active.status_code == 201

        reg_del = client.post(
            "/api/v1/auth/register",
            json={"identifier": "deleting_user@example.com", "password": "StrongPassword!123"},
        )
        assert reg_del.status_code == 201
        del_user_id = reg_del.json()["user"]["id"]
        del_existing_token = reg_del.json()["access_token"]

        # Active user login continues to work normally
        active_login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "active_user@example.com", "password": "StrongPassword!123"},
        )
        assert active_login.status_code == 200
        assert (
            client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {active_login.json()['access_token']}"},
            ).status_code
            == 200
        )

        # Transition deleting_user -> status='deleting' via RecordingRepository cleanup prep
        rec_repo = SQLiteRecordingRepository(db_path=cfg.sqlite_db_path)
        rec_repo.prepare_user_cleanup(
            user_id=del_user_id,
            current_worker_instance_id="wrk_test",
            active_upload_keys=(),
            updated_at="2026-01-02T00:00:00+00:00",
        )

        with sqlite3.connect(str(cfg.sqlite_db_path)) as conn:
            sessions_before = conn.execute(
                "SELECT COUNT(*) FROM user_sessions WHERE user_id = ?",
                (del_user_id,),
            ).fetchone()[0]

        # Existing session rejected
        assert (
            client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {del_existing_token}"},
            ).status_code
            == 401
        )

        # Login for deleting user rejected without leaking lifecycle details or creating a session
        del_login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "deleting_user@example.com", "password": "StrongPassword!123"},
        )
        assert del_login.status_code == 401
        assert del_login.json()["error"]["code"] == "INVALID_CREDENTIALS"
        assert "deleting" not in del_login.text.lower()

        # Direct create_session guard rejects deleting users atomically
        auth_repo = app.state.auth_service._repo
        with pytest.raises(UnauthorizedError):
            auth_repo.create_session(
                session_id="ses_should_fail",
                user_id=del_user_id,
                token_hash="hash_should_fail",
                expires_at="2099-01-01T00:00:00+00:00",
                created_at="2026-01-02T00:00:00+00:00",
            )

        with sqlite3.connect(str(cfg.sqlite_db_path)) as conn:
            sessions_after = conn.execute(
                "SELECT COUNT(*) FROM user_sessions WHERE user_id = ?",
                (del_user_id,),
            ).fetchone()[0]
        assert sessions_after == sessions_before

        # Active user login remains unaffected
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"identifier": "active_user@example.com", "password": "StrongPassword!123"},
            ).status_code
            == 200
        )
