"""Pinning lists and forms to the top of a workspace."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from voice_engine.core.config import Settings
from voice_engine.main import create_app

pytestmark = pytest.mark.integration


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        gemini_api_key=None,
        audio_temp_directory=tmp_path / "audio_tmp",
        recording_storage_directory=tmp_path / "recordings",
        sqlite_db_path=tmp_path / "pins.db",
        rate_limit_enabled=False,
    )


def _register(client: TestClient, email: str) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register", json={"identifier": email, "password": "StrongPassword!123"}
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    ws = client.post("/api/v1/auth/workspaces", headers=headers, json={"name": "Shop"})
    return headers, ws.json()["workspace"]["id"]


def test_pin_unpin_lists_and_forms(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path))) as client:
        headers, ws = _register(client, "pins@example.com")
        other, other_ws = _register(client, "other@example.com")
        list_id = client.post(
            f"/api/v1/workspaces/{ws}/lists", headers=headers, json={"title": "Monthly"}
        ).json()["list"]["list_id"]
        form_id = client.post(
            f"/api/v1/workspaces/{ws}/form-submissions",
            headers=headers,
            json={"template_key": "tailor_measurement"},
        ).json()["submission"]["submission_id"]
        base = f"/api/v1/workspaces/{ws}/pins"

        assert client.get(base, headers=headers).json()["pins"] == []
        assert client.put(f"{base}/list/{list_id}", headers=headers).status_code == 200
        assert client.put(f"{base}/form/{form_id}", headers=headers).status_code == 200
        assert (
            client.put(f"{base}/list/{list_id}", headers=headers).status_code == 200
        )  # twice is fine
        pins = client.get(base, headers=headers).json()["pins"]
        assert [(p["item_type"], p["item_id"]) for p in pins] == [
            ("form", form_id),
            ("list", list_id),
        ]

        # Bad input and other people's things.
        assert (
            client.put(f"{base}/run/{list_id}", headers=headers).json()["error"]["code"]
            == "PIN_INVALID_TYPE"
        )
        assert client.put(f"{base}/list/lst_missing", headers=headers).status_code == 404
        assert client.get(base, headers=other).status_code == 404
        other_base = f"/api/v1/workspaces/{other_ws}/pins"
        assert client.put(f"{other_base}/list/{list_id}", headers=other).status_code == 404

        # Unpin, and deleting a pinned item drops its pin.
        assert client.delete(f"{base}/form/{form_id}", headers=headers).status_code == 204
        assert [p["item_id"] for p in client.get(base, headers=headers).json()["pins"]] == [list_id]
        assert client.delete(f"/api/v1/lists/{list_id}", headers=headers).status_code in (200, 204)
        assert client.get(base, headers=headers).json()["pins"] == []
