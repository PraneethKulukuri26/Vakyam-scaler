"""HTTP flow tests for voice-filled forms with a scripted (fake) AI filler."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from voice_engine.application.forms.ports import FormFillProposal, FormFillRequest
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import build_form_service
from voice_engine.main import create_app

pytestmark = pytest.mark.integration


class _ScriptedFiller:
    def __init__(self, script: Callable[[FormFillRequest, int], dict[str, Any]]) -> None:
        self._script = script
        self.calls: list[FormFillRequest] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def propose(self, request: FormFillRequest) -> FormFillProposal:
        self.calls.append(request)
        raw = self._script(request, len(self.calls))
        return FormFillProposal(
            outcome=raw.get("outcome", "apply"),
            summary=raw.get("summary", ""),
            operations=raw.get("operations", []),
            questions=raw.get("questions", []),
            llm_model="fake",
            llm_latency_ms=1,
        )


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        gemini_api_key=None,
        audio_temp_directory=tmp_path / "audio_tmp",
        recording_storage_directory=tmp_path / "recordings",
        sqlite_db_path=tmp_path / "forms.db",
        rate_limit_enabled=False,
    )


def _register(client: TestClient, email: str) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register", json={"identifier": email, "password": "StrongPassword!123"}
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    ws = client.post("/api/v1/auth/workspaces", headers=headers, json={"name": "Survey Team"})
    assert ws.status_code == 201
    return headers, ws.json()["workspace"]["id"]


FAMILY = (
    "We are three. My father is the head, my mother, and me. "
    "All of us have Aadhaar. Village Kondapur."
)


def _script(request: FormFillRequest, call: int) -> dict[str, Any]:
    if call == 1:
        return {
            "summary": "Added 3 members.",
            "operations": [
                {
                    "op_type": "set_value",
                    "path": "household.declared_member_count",
                    "value": "3",
                    "source_quote": "We are three",
                },
                {
                    "op_type": "set_value",
                    "path": "household.village",
                    "value": "Kondapur",
                    "source_quote": "Village Kondapur",
                },
                *[
                    {"op_type": "add_item", "group_path": "members", "client_ref": r}
                    for r in ("f", "m", "me")
                ],
                {
                    "op_type": "set_value",
                    "path": "members[+f].relation_to_head",
                    "value": "HEAD",
                    "source_quote": "My father is the head",
                },
                {
                    "op_type": "set_value",
                    "path": "members[+f].sex",
                    "value": "M",
                    "source_quote": "My father is the head",
                },
                {
                    "op_type": "set_value",
                    "path": "members[+m].relation_to_head",
                    "value": "SPOUSE",
                    "source_quote": "my mother",
                },
                {
                    "op_type": "set_value",
                    "path": "members[+m].sex",
                    "value": "F",
                    "source_quote": "my mother",
                },
                {
                    "op_type": "set_value",
                    "path": "members[+me].relation_to_head",
                    "value": "SON",
                    "source_quote": "and me",
                },
                {
                    "op_type": "broadcast_value",
                    "group_path": "members",
                    "field": "has_aadhaar",
                    "value": "true",
                    "source_quote": "All of us have Aadhaar",
                },
                {
                    "op_type": "set_value",
                    "path": "household.ration_card_type",
                    "value": "BPL",
                    "source_quote": "we have a white card",
                },  # invented quote → rejected
            ],
        }
    # Answer to "how old is the father?"
    head = request.current_state[1]["items"][0]["item_path"]
    return {
        "summary": "Father is 52.",
        "operations": [
            {
                "op_type": "set_value",
                "path": f"{head}.age",
                "value": "52",
                "source_quote": request.transcript,
            }
        ],
    }


def test_full_form_flow(tmp_path: Path) -> None:
    cfg = _settings(tmp_path)
    app = create_app(cfg)
    with TestClient(app) as client:
        filler = _ScriptedFiller(_script)
        app.state.form_service = build_form_service(
            cfg, recording_service=app.state.recording_service
        )
        app.state.form_service._filler = filler  # inject the scripted AI
        headers, ws = _register(client, "forms@example.com")
        other, _ = _register(client, "other@example.com")

        templates = client.get("/api/v1/form-templates", headers=headers).json()["templates"]
        assert {t["key"] for t in templates} == {"household_survey", "tailor_measurement"}

        created = client.post(
            f"/api/v1/workspaces/{ws}/form-submissions",
            headers=headers,
            json={"template_key": "household_survey"},
        )
        assert created.status_code == 201
        body = created.json()
        sid, rev = body["submission"]["submission_id"], body["submission"]["revision"]
        assert body["issues"][0]["kind"] == "missing_items"

        # Another user cannot see or fill it.
        assert client.get(f"/api/v1/form-submissions/{sid}", headers=other).status_code == 404

        fill = client.post(
            f"/api/v1/form-submissions/{sid}/fill",
            headers=headers,
            json={"idempotency_key": "k1", "text": FAMILY},
        )
        assert fill.status_code == 200, fill.text
        view = fill.json()
        members = view["data"]["members"]["items"]
        assert len(members) == 3
        assert view["last_run"]["status"] == "applied"
        assert any("not in what was said" in r for r in view["last_run"]["rejected"])
        assert view["data"]["household"]["values"].get("ration_card_type") is None
        assert all(m["values"]["has_aadhaar"]["value"] is True for m in members)

        # Retrying the same request does not call the AI again or duplicate members.
        again = client.post(
            f"/api/v1/form-submissions/{sid}/fill",
            headers=headers,
            json={"idempotency_key": "k1", "text": FAMILY},
        ).json()
        assert len(again["data"]["members"]["items"]) == 3 and len(filler.calls) == 1

        rev = view["submission"]["revision"]
        missing = {q["issue_id"] for q in view["questions"]}
        assert missing and all(q.startswith("missing:") for q in missing)

        # Answer one question by text, linked to the issue.
        age_q = next(q for q in view["questions"] if q["path"].endswith(".age"))
        answered = client.post(
            f"/api/v1/form-submissions/{sid}/fill",
            headers=headers,
            json={
                "idempotency_key": "k2",
                "text": "52",
                "answering_issue_id": age_q["issue_id"],
            },
        ).json()
        assert answered["data"]["members"]["items"][0]["values"]["age"]["value"] == 52
        assert filler.calls[-1].answering_question

        # Manual edit: tap an option; "Don't know" for another member.
        rev = answered["submission"]["revision"]
        m2, m3 = [m["id"] for m in answered["data"]["members"]["items"][1:]]
        edited = client.post(
            f"/api/v1/form-submissions/{sid}/edits",
            headers=headers,
            json={
                "expected_revision": rev,
                "operations": [
                    {"op_type": "set_value", "path": f"members[@{m2}].age", "value": "47"},
                    {"op_type": "mark_state", "path": f"members[@{m3}].age", "state": "unknown"},
                    {"op_type": "set_value", "path": f"members[@{m3}].sex", "value": "M"},
                ],
            },
        )
        assert edited.status_code == 200, edited.text
        rev = edited.json()["submission"]["revision"]

        # Stale revision is rejected.
        stale = client.post(
            f"/api/v1/form-submissions/{sid}/edits",
            headers=headers,
            json={
                "expected_revision": rev - 1,
                "operations": [
                    {"op_type": "set_value", "path": "household.house_number", "value": "12"}
                ],
            },
        )
        assert stale.status_code == 409

        # Undo restores the previous revision's data.
        undone = client.post(
            f"/api/v1/form-submissions/{sid}/undo", headers=headers, json={"expected_revision": rev}
        ).json()
        assert undone["data"]["members"]["items"][1]["values"].get("age") is None
        rev = undone["submission"]["revision"]
        redo = client.post(
            f"/api/v1/form-submissions/{sid}/edits",
            headers=headers,
            json={
                "expected_revision": rev,
                "operations": [
                    {"op_type": "set_value", "path": f"members[@{m2}].age", "value": "47"},
                    {"op_type": "mark_state", "path": f"members[@{m3}].age", "state": "unknown"},
                    {"op_type": "set_value", "path": f"members[@{m3}].sex", "value": "M"},
                ],
            },
        ).json()
        rev = redo["submission"]["revision"]
        assert redo["completion"]["percent"] == 100 and not [
            i for i in redo["issues"] if i["level"] == "error"
        ]

        # Skip hides a question without changing data.
        q = client.get(f"/api/v1/form-submissions/{sid}", headers=headers).json()

        # Export CSV with BOM and JSON with codes.
        csv_resp = client.get(f"/api/v1/form-submissions/{sid}/export?format=csv", headers=headers)
        assert csv_resp.status_code == 200 and csv_resp.content.startswith("﻿".encode())
        assert "HEAD" in csv_resp.content.decode("utf-8")
        json_resp = client.get(
            f"/api/v1/form-submissions/{sid}/export?format=json", headers=headers
        ).json()
        assert json_resp["data"]["members"][0]["relation_to_head"] == "HEAD"

        # Submit, then the form is read-only.
        submitted = client.post(
            f"/api/v1/form-submissions/{sid}/submit",
            headers=headers,
            json={"expected_revision": q["submission"]["revision"]},
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["submission"]["status"] == "submitted"
        locked = client.post(
            f"/api/v1/form-submissions/{sid}/fill",
            headers=headers,
            json={"idempotency_key": "k9", "text": "add my sister"},
        )
        assert locked.status_code == 409

        listed = client.get(f"/api/v1/workspaces/{ws}/form-submissions", headers=headers).json()[
            "forms"
        ]
        assert [f["submission_id"] for f in listed] == [sid]

        assert client.delete(f"/api/v1/form-submissions/{sid}", headers=headers).status_code == 204
        assert client.get(f"/api/v1/form-submissions/{sid}", headers=headers).status_code == 404


def test_submit_blocked_with_errors_and_warning_confirmation(tmp_path: Path) -> None:
    cfg = _settings(tmp_path)
    app = create_app(cfg)
    with TestClient(app) as client:
        headers, ws = _register(client, "rules@example.com")
        sid = client.post(
            f"/api/v1/workspaces/{ws}/form-submissions",
            headers=headers,
            json={"template_key": "household_survey"},
        ).json()["submission"]["submission_id"]
        blocked = client.post(
            f"/api/v1/form-submissions/{sid}/submit", headers=headers, json={"expected_revision": 1}
        )
        assert (
            blocked.status_code == 422 and blocked.json()["error"]["code"] == "FORM_SUBMIT_BLOCKED"
        )

        ops = [
            {"op_type": "set_value", "path": "household.village", "value": "Ameerpet"},
            {"op_type": "add_item", "group_path": "members", "client_ref": "a"},
            {"op_type": "add_item", "group_path": "members", "client_ref": "b"},
        ]
        view = client.post(
            f"/api/v1/form-submissions/{sid}/edits",
            headers=headers,
            json={"expected_revision": 1, "operations": ops},
        ).json()
        a, b = [m["id"] for m in view["data"]["members"]["items"]]
        fill = [
            {"op_type": "set_value", "path": f"members[@{a}].relation_to_head", "value": "HEAD"},
            {"op_type": "set_value", "path": f"members[@{a}].sex", "value": "M"},
            {"op_type": "set_value", "path": f"members[@{a}].age", "value": "40"},
            {"op_type": "set_value", "path": f"members[@{a}].has_aadhaar", "value": "yes"},
            {"op_type": "set_value", "path": f"members[@{b}].relation_to_head", "value": "SON"},
            {"op_type": "set_value", "path": f"members[@{b}].sex", "value": "M"},
            {"op_type": "set_value", "path": f"members[@{b}].age", "value": "45"},
            {"op_type": "set_value", "path": f"members[@{b}].has_aadhaar", "value": "no"},
        ]
        view = client.post(
            f"/api/v1/form-submissions/{sid}/edits",
            headers=headers,
            json={"expected_revision": 2, "operations": fill},
        ).json()
        assert any(i["level"] == "warning" for i in view["issues"])
        warn = client.post(
            f"/api/v1/form-submissions/{sid}/submit", headers=headers, json={"expected_revision": 3}
        )
        assert warn.status_code == 422 and warn.json()["error"]["code"] == "FORM_HAS_WARNINGS"
        ok = client.post(
            f"/api/v1/form-submissions/{sid}/submit",
            headers=headers,
            json={"expected_revision": 3, "accept_warnings": True},
        )
        assert ok.status_code == 200

        bad = client.post(
            f"/api/v1/workspaces/{ws}/form-submissions",
            headers=headers,
            json={"template_key": "does_not_exist"},
        )
        assert bad.status_code == 404


def test_fill_without_ai_configured_is_honest(tmp_path: Path) -> None:
    cfg = _settings(tmp_path)
    app = create_app(cfg)
    with TestClient(app) as client:
        headers, ws = _register(client, "noai@example.com")
        sid = client.post(
            f"/api/v1/workspaces/{ws}/form-submissions",
            headers=headers,
            json={"template_key": "tailor_measurement"},
        ).json()["submission"]["submission_id"]
        resp = client.post(
            f"/api/v1/form-submissions/{sid}/fill",
            headers=headers,
            json={"idempotency_key": "x", "text": "shirt chest 38"},
        )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "INTELLIGENCE_NOT_CONFIGURED"
