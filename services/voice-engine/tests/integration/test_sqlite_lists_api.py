"""Integration tests for SQLite Lists, Revisions, Exports, Migrations, and UseCases API."""

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from voice_engine.core.config import Settings
from voice_engine.domain.lists.entities import ListActorType
from voice_engine.domain.recordings.exceptions import (
    UserDeletionInProgressError,
    WorkspaceDeletionInProgressError,
)
from voice_engine.infrastructure.persistence.sqlite_auth_repository import SQLiteAuthRepository
from voice_engine.infrastructure.persistence.sqlite_list_repository import SQLiteListRepository
from voice_engine.infrastructure.persistence.sqlite_recording_repository import (
    SQLiteRecordingRepository,
)
from voice_engine.main import create_app

pytestmark = pytest.mark.integration


def _settings(tmp_path: Path, db_name: str = "vakyam_lists.db") -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        gemini_api_key=None,
        audio_temp_directory=tmp_path / "audio",
        sqlite_db_path=tmp_path / db_name,
        rate_limit_enabled=False,
    )


def _register_and_workspace(
    client: TestClient,
    *,
    email: str,
    ws_name: str,
) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"identifier": email, "password": "StrongPassword!123"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    ws = client.post(
        "/api/v1/auth/workspaces",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": ws_name},
    )
    assert ws.status_code == 201
    return token, ws.json()["workspace"]["id"]


def test_lists_crud_revisions_concurrency_exports_and_isolation(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))

    with TestClient(app) as client:
        # 1. Use-case registry endpoint enforces auth & returns CREATE_LIST
        unauth_uc = client.get("/api/v1/use-cases")
        assert unauth_uc.status_code == 401

        token_a, ws_a = _register_and_workspace(
            client, email="owner_a@example.com", ws_name="Kalyan Store"
        )
        token_b, ws_b = _register_and_workspace(
            client, email="owner_b@example.com", ws_name="Other Shop"
        )

        uc_resp = client.get(
            "/api/v1/use-cases",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert uc_resp.status_code == 200
        uc_items = uc_resp.json()["use_cases"]
        assert len(uc_items) == 1
        assert uc_items[0]["id"] == "CREATE_LIST"
        assert uc_items[0]["intelligence_ready"] is False

        # 2. Create list with initial items & original regional names + exact Decimal quantities
        created = client.post(
            f"/api/v1/workspaces/{ws_a}/lists",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "title": "Vegetable Shopping List",
                "description": "Morning market run",
                "items": [
                    {
                        "name": "Carrot",
                        "original_name": "క్యారెట్",
                        "category_name": "Vegetables",
                        "quantity": "1.50",
                        "unit": "kg",
                    },
                    {
                        "name": "Rice",
                        "original_name": "బియ్యం",
                        "category_name": "Grains",
                        "quantity": 2,
                        "unit": "kg",
                    },
                ],
            },
        )
        assert created.status_code == 201
        list_obj = created.json()["list"]
        list_id = list_obj["list_id"]
        assert list_obj["revision"] == 1
        assert len(list_obj["categories"]) == 2
        carrot_item = list_obj["categories"][0]["items"][0]
        assert carrot_item["quantity"] == "1.5"
        assert carrot_item["original_name"] == "క్యారెట్"

        # 3. Cross-workspace / cross-user isolation check
        assert (
            client.get(
                f"/api/v1/workspaces/{ws_a}/lists",
                headers={"Authorization": f"Bearer {token_b}"},
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/v1/lists/{list_id}",
                headers={"Authorization": f"Bearer {token_b}"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/lists/{list_id}/items",
                headers={"Authorization": f"Bearer {token_b}"},
                json={"expected_revision": 1, "name": "Hacked Item"},
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/v1/lists/{list_id}/export?format=md",
                headers={"Authorization": f"Bearer {token_b}"},
            ).status_code
            == 404
        )
        assert ws_b != ws_a

        # 4. Add item & edit item & check optimistic concurrency (stale revision -> 409)
        added = client.post(
            f"/api/v1/lists/{list_id}/items",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "expected_revision": 1,
                "name": "Sunflower oil",
                "category_name": "Cooking Essentials",
                "quantity": "1",
                "unit": "litre",
            },
        )
        assert added.status_code == 201
        assert added.json()["list"]["revision"] == 2

        stale_edit = client.patch(
            f"/api/v1/lists/{list_id}",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"expected_revision": 1, "title": "Stale Rename"},
        )
        assert stale_edit.status_code == 409
        assert stale_edit.json()["error"]["code"] == "REVISION_CONFLICT"
        assert stale_edit.json()["error"]["details"] == {
            "expected_revision": 1,
            "actual_revision": 2,
        }

        renamed = client.patch(
            f"/api/v1/lists/{list_id}",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"expected_revision": 2, "title": "Grocery Shopping List"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["list"]["revision"] == 3

        # 5. Category rename + non-empty category deletion rejected + item edit
        veg_cat_id = renamed.json()["list"]["categories"][0]["category_id"]
        non_empty_del = client.delete(
            f"/api/v1/lists/{list_id}/categories/{veg_cat_id}?expected_revision=3",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert non_empty_del.status_code == 422

        updated_item = client.patch(
            f"/api/v1/lists/{list_id}/items/{carrot_item['item_id']}",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"expected_revision": 3, "quantity": "2.25", "checked": True},
        )
        assert updated_item.status_code == 200
        assert updated_item.json()["list"]["revision"] == 4

        # 6. Revision history & non-destructive restoration back to v1
        revs_resp = client.get(
            f"/api/v1/lists/{list_id}/revisions",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert revs_resp.status_code == 200
        revs = revs_resp.json()["revisions"]
        assert [r["revision_number"] for r in revs] == [4, 3, 2, 1]
        rev1_id = revs[-1]["revision_id"]

        restored = client.post(
            f"/api/v1/lists/{list_id}/restore/{rev1_id}",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"expected_revision": 4},
        )
        assert restored.status_code == 200
        restored_list = restored.json()["list"]
        assert restored_list["revision"] == 5
        assert restored_list["title"] == "Vegetable Shopping List"
        assert len(restored_list["categories"]) == 2
        assert restored_list["categories"][0]["items"][0]["quantity"] == "1.5"

        revs_after = client.get(
            f"/api/v1/lists/{list_id}/revisions",
            headers={"Authorization": f"Bearer {token_a}"},
        ).json()["revisions"]
        assert [r["revision_number"] for r in revs_after] == [5, 4, 3, 2, 1]
        assert revs_after[0]["actor_type"] == "restore"

        # 7. Exports reflect current canonical revision (v5)
        md_exp = client.get(
            f"/api/v1/lists/{list_id}/export?format=md",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert md_exp.status_code == 200
        assert "# Vegetable Shopping List" in md_exp.text
        assert "1.5 kg" in md_exp.text

        json_exp = client.get(
            f"/api/v1/lists/{list_id}/export?format=json",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert json_exp.status_code == 200
        assert json.loads(json_exp.text)["revision"] == 5

        csv_exp = client.get(
            f"/api/v1/lists/{list_id}/export?format=csv",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert csv_exp.status_code == 200
        assert "Carrot" in csv_exp.text


def test_additive_migration_preserves_existing_auth_db_and_survives_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "existing_legacy.db"

    # Simulate an existing pre-Phase-1 SQLite database populated strictly by SQLiteAuthRepository.
    auth_repo = SQLiteAuthRepository(db_path=db_path)
    auth_repo.initialize()

    app_pre_cfg = _settings(tmp_path, "existing_legacy.db")
    auth_only_client_repo = SQLiteAuthRepository(db_path=app_pre_cfg.sqlite_db_path)
    auth_only_client_repo.create_user(
        user_id="usr_legacy_01",
        identifier="legacy@vakyam.in",
        display_name="Legacy Owner",
        password_hash="scrypt$16384$8$1$00$00",
        created_at="2026-01-01T00:00:00+00:00",
    )
    auth_only_client_repo.create_workspace(
        workspace_id="ws_legacy_01",
        user_id="usr_legacy_01",
        name="Legacy Shop",
        name_normalized="legacy shop",
        purpose=None,
        created_at="2026-01-01T00:00:00+00:00",
    )

    # Apply additive list schema migrations on copy of existing DB and simulate restart.
    list_repo = SQLiteListRepository(db_path=db_path)
    list_repo.initialize()
    list_repo.initialize()  # idempotent second pass

    with sqlite3.connect(str(db_path)) as conn:
        migrations = conn.execute(
            "SELECT version, name FROM schema_migrations ORDER BY version"
        ).fetchall()
        assert migrations == [
            (1, "001_create_list_artifact_tables"),
            (2, "002_create_recording_and_parent_lifecycle_tables"),
        ]
        users = conn.execute("SELECT identifier FROM users").fetchall()
        assert users == [("legacy@vakyam.in",)]
        workspaces = conn.execute("SELECT name FROM user_workspaces").fetchall()
        assert workspaces == [("Legacy Shop",)]

    app1 = create_app(app_pre_cfg)
    with TestClient(app1):
        pass

    # Verify fresh DB initialization works too and surviving restart keeps data intact.
    fresh_settings = _settings(tmp_path, "fresh_install.db")
    fresh_app = create_app(fresh_settings)
    with TestClient(fresh_app) as fresh_client:
        tok, ws_id = _register_and_workspace(
            fresh_client, email="fresh@example.com", ws_name="Fresh Store"
        )
        created = fresh_client.post(
            f"/api/v1/workspaces/{ws_id}/lists",
            headers={"Authorization": f"Bearer {tok}"},
            json={"title": "Fresh List"},
        )
        assert created.status_code == 201
        list_id = created.json()["list"]["list_id"]

    restarted_app = create_app(fresh_settings)
    with TestClient(restarted_app) as client2:
        login = client2.post(
            "/api/v1/auth/login",
            json={"identifier": "fresh@example.com", "password": "StrongPassword!123"},
        )
        assert login.status_code == 200
        tok2 = login.json()["access_token"]
        fetched = client2.get(
            f"/api/v1/lists/{list_id}",
            headers={"Authorization": f"Bearer {tok2}"},
        )
        assert fetched.status_code == 200
        assert fetched.json()["list"]["title"] == "Fresh List"


def test_http_quantity_validation_rejects_booleans_and_floats_strictly(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, "strict_qty.db"))

    with TestClient(app) as client:
        token, ws_id = _register_and_workspace(
            client, email="qty@example.com", ws_name="Strict Qty Shop"
        )
        headers = {"Authorization": f"Bearer {token}"}

        for bad_qty in (True, False, 2.0, 1.5, 0.0):
            create_bad = client.post(
                f"/api/v1/workspaces/{ws_id}/lists",
                headers=headers,
                json={
                    "title": "Bad Qty",
                    "items": [{"name": "Rice", "quantity": bad_qty}],
                },
            )
            assert create_bad.status_code == 422, f"Expected 422 on create for {bad_qty!r}"

        created = client.post(
            f"/api/v1/workspaces/{ws_id}/lists",
            headers=headers,
            json={
                "title": "Valid Qty",
                "items": [{"name": "Rice", "quantity": 2}],
            },
        )
        assert created.status_code == 201
        list_obj = created.json()["list"]
        list_id = list_obj["list_id"]
        item_id = list_obj["categories"][0]["items"][0]["item_id"]
        assert list_obj["categories"][0]["items"][0]["quantity"] == "2"

        for bad_qty in (True, False, 2.0, 1.25):
            add_bad = client.post(
                f"/api/v1/lists/{list_id}/items",
                headers=headers,
                json={"expected_revision": 1, "name": "Oil", "quantity": bad_qty},
            )
            assert add_bad.status_code == 422, f"Expected 422 on add for {bad_qty!r}"

            patch_bad = client.patch(
                f"/api/v1/lists/{list_id}/items/{item_id}",
                headers=headers,
                json={"expected_revision": 1, "quantity": bad_qty},
            )
            assert patch_bad.status_code == 422, f"Expected 422 on update for {bad_qty!r}"

        add_str = client.post(
            f"/api/v1/lists/{list_id}/items",
            headers=headers,
            json={"expected_revision": 1, "name": "Oil", "quantity": "0.750", "unit": "L"},
        )
        assert add_str.status_code == 201
        assert add_str.json()["list"]["categories"][0]["items"][1]["quantity"] == "0.75"

        patch_str = client.patch(
            f"/api/v1/lists/{list_id}/items/{item_id}",
            headers=headers,
            json={"expected_revision": 2, "quantity": "3.250"},
        )
        assert patch_str.status_code == 200
        assert patch_str.json()["list"]["categories"][0]["items"][0]["quantity"] == "3.25"

        patch_int = client.patch(
            f"/api/v1/lists/{list_id}/items/{item_id}",
            headers=headers,
            json={"expected_revision": 3, "quantity": 4},
        )
        assert patch_int.status_code == 200
        assert patch_int.json()["list"]["categories"][0]["items"][0]["quantity"] == "4"


def test_list_creation_enforces_parent_lifecycle_inside_transaction(tmp_path: Path) -> None:
    cfg = _settings(tmp_path, "list_parent_lifecycle.db")
    app = create_app(cfg)

    with TestClient(app) as client:
        tok_a, ws_a1 = _register_and_workspace(
            client, email="list_race_a@example.com", ws_name="Store A1"
        )
        headers_a = {"Authorization": f"Bearer {tok_a}"}
        user_a = client.get("/api/v1/auth/me", headers=headers_a).json()["user"]["id"]
        ws_a2 = client.post(
            "/api/v1/auth/workspaces",
            headers=headers_a,
            json={"name": "Store A2"},
        ).json()["workspace"]["id"]

        tok_b, ws_b1 = _register_and_workspace(
            client, email="list_race_b@example.com", ws_name="Store B1"
        )
        headers_b = {"Authorization": f"Bearer {tok_b}"}
        user_b = client.get("/api/v1/auth/me", headers=headers_b).json()["user"]["id"]

        list_repo = SQLiteListRepository(db_path=cfg.sqlite_db_path)
        rec_repo = SQLiteRecordingRepository(db_path=cfg.sqlite_db_path)

        # Test A: List creation acquires transaction first -> commits -> workspace deletion cascades
        created_first = list_repo.create_list(
            list_id="lst_wins_1",
            workspace_id=ws_a1,
            user_id=user_a,
            title="Winner List",
            title_is_manual=True,
            description=None,
            initial_operations=(),
            summary="Created",
            actor_type=ListActorType.USER,
            actor_id=user_a,
            created_at="2026-01-01T00:00:00+00:00",
        )
        assert created_first.id == "lst_wins_1"
        rec_repo.prepare_workspace_cleanup(
            user_id=user_a,
            workspace_id=ws_a1,
            current_worker_instance_id="wrk_t",
            active_upload_keys=(),
            updated_at="2026-01-01T00:00:01+00:00",
        )
        ws_del = rec_repo.finalize_delete_workspace(
            workspace_id=ws_a1,
            user_id=user_a,
            require_active_user=True,
        )
        assert ws_del == "deleted"
        with sqlite3.connect(str(cfg.sqlite_db_path)) as conn:
            assert conn.execute(
                "SELECT COUNT(*) FROM lists WHERE workspace_id = ?", (ws_a1,)
            ).fetchone() == (0,)

        # Test B: Workspace deletion wins -> direct repository create_list rejects without inserting
        rec_repo.prepare_workspace_cleanup(
            user_id=user_a,
            workspace_id=ws_a2,
            current_worker_instance_id="wrk_t",
            active_upload_keys=(),
            updated_at="2026-01-01T00:00:02+00:00",
        )
        with pytest.raises(WorkspaceDeletionInProgressError):
            list_repo.create_list(
                list_id="lst_blocked_ws",
                workspace_id=ws_a2,
                user_id=user_a,
                title="Blocked List",
                title_is_manual=True,
                description=None,
                initial_operations=(),
                summary="Created",
                actor_type=ListActorType.USER,
                actor_id=user_a,
                created_at="2026-01-01T00:00:03+00:00",
            )
        api_ws_blocked = client.post(
            f"/api/v1/workspaces/{ws_a2}/lists",
            headers=headers_a,
            json={"title": "API Blocked"},
        )
        assert api_ws_blocked.status_code in {404, 409}
        with sqlite3.connect(str(cfg.sqlite_db_path)) as conn:
            assert conn.execute(
                "SELECT COUNT(*) FROM lists WHERE workspace_id = ?", (ws_a2,)
            ).fetchone() == (0,)

        # Test C: User deletion wins -> direct repository create_list rejects without inserting
        rec_repo.prepare_user_cleanup(
            user_id=user_b,
            current_worker_instance_id="wrk_t",
            active_upload_keys=(),
            updated_at="2026-01-01T00:00:04+00:00",
        )
        with pytest.raises(UserDeletionInProgressError):
            list_repo.create_list(
                list_id="lst_blocked_usr",
                workspace_id=ws_b1,
                user_id=user_b,
                title="Blocked User List",
                title_is_manual=True,
                description=None,
                initial_operations=(),
                summary="Created",
                actor_type=ListActorType.USER,
                actor_id=user_b,
                created_at="2026-01-01T00:00:05+00:00",
            )
        with sqlite3.connect(str(cfg.sqlite_db_path)) as conn:
            assert conn.execute(
                "SELECT COUNT(*) FROM lists WHERE user_id = ?", (user_b,)
            ).fetchone() == (0,)
