"""Integration tests for Phase 3D HTTP Processing APIs, clarifications, and atomic list flow."""

import json
from collections.abc import Callable
from pathlib import Path
from threading import RLock
from typing import Any

import pytest
from fastapi.testclient import TestClient
from voice_engine.application.intelligence import LLMIntegrationService
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import (
    build_audio_ingestion_service,
    build_llm_integration_service,
    build_processing_service,
    build_recording_service,
    build_transcription_service,
    build_use_case_registry,
)
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.transcription.entities import ProviderTranscript, TranscriptSegment
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)
from voice_engine.main import create_app
from voice_engine.use_cases.llm_ports import (
    LLMProviderCapabilities,
    StructuredLLMRequest,
    StructuredLLMResponse,
)

from tests.audio_fixtures import build_wav_bytes

pytestmark = pytest.mark.integration


class _FakeSTTProvider:
    def __init__(self, transcript: str = "బియ్యం రెండు కిలోలు మరియు పాలు ఒక లీటర్") -> None:
        self.transcript = transcript
        self._capabilities = ProviderCapabilities(
            provider_name="sarvam",
            model="saaras:v4",
            supports_auto_language=True,
            supports_segments=True,
            supports_vocabulary_hints=True,
            max_duration_ms=30_000,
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
        lang = (options.language if options else None) or "te-IN"
        return ProviderTranscript(
            transcript=self.transcript,
            detected_language=lang,
            language_confidence=0.97,
            segments=(
                TranscriptSegment(
                    text=self.transcript,
                    start_ms=0,
                    end_ms=audio.duration_ms or 500,
                ),
            ),
            provider_name="sarvam",
            provider_model="saaras:v4",
            latency_ms=35,
            request_id="req_stt_fake",
        )


class _FakeStructuredLLMClient:
    def __init__(self, responder: Callable[[dict[str, Any], int], dict[str, Any]]) -> None:
        self._responder = responder
        self.calls: list[dict[str, Any]] = []
        self._capabilities = LLMProviderCapabilities(
            provider_name="gemini",
            model="gemini-2.5-flash",
            supports_strict_json_schema=True,
            max_output_tokens=4096,
        )

    @property
    def capabilities(self) -> LLMProviderCapabilities:
        return self._capabilities

    async def generate_structured(
        self,
        request: StructuredLLMRequest,
    ) -> StructuredLLMResponse:
        payload = json.loads(request.user_payload_json)
        self.calls.append(payload)
        raw_obj = self._responder(payload, len(self.calls))
        return StructuredLLMResponse(
            raw_json_text=json.dumps(raw_obj),
            provider_name="gemini",
            model="gemini-2.5-flash",
            latency_ms=48,
            request_id=f"req_llm_{len(self.calls)}",
            input_tokens=110,
            output_tokens=65,
            total_tokens=175,
        )


def _settings(tmp_path: Path, db_name: str = "vakyam_processing_api.db") -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        gemini_api_key=None,
        audio_temp_directory=tmp_path / "audio_tmp",
        recording_storage_directory=tmp_path / "recordings_durable",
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


def _wire_fake_services(
    client: TestClient,
    settings: Settings,
    *,
    stt_transcript: str = "బియ్యం రెండు కిలోలు మరియు పాలు",
    llm_responder: Callable[[dict[str, Any], int], dict[str, Any]] | None = None,
) -> _FakeStructuredLLMClient | None:
    lock = RLock()
    stt_provider = _FakeSTTProvider(transcript=stt_transcript)
    ingestion = build_audio_ingestion_service(settings)
    transcription_svc = build_transcription_service(
        settings,
        audio_ingestion=ingestion,
        provider=stt_provider,
    )
    fake_llm = _FakeStructuredLLMClient(llm_responder) if llm_responder is not None else None
    llm_svc = (
        build_llm_integration_service(settings, provider=fake_llm)
        if fake_llm is not None
        else LLMIntegrationService(provider=None)
    )
    registry = build_use_case_registry(settings, llm_service=llm_svc)
    recording_svc = build_recording_service(
        settings,
        transcription_service=transcription_svc,
        worker_instance_id="wrk_test_api",
        sqlite_lock=lock,
        initialize_schema=False,
    )
    processing_svc = build_processing_service(
        settings,
        recording_service=recording_svc,
        list_service=client.app.state.list_service,  # type: ignore[union-attr]
        use_case_registry=registry,
        worker_instance_id="wrk_test_api",
        sqlite_lock=lock,
        initialize_schema=False,
    )
    client.app.state.transcription_service = transcription_svc  # type: ignore[union-attr]
    client.app.state.llm_service = llm_svc  # type: ignore[union-attr]
    client.app.state.use_case_registry = registry  # type: ignore[union-attr]
    client.app.state.recording_service = recording_svc  # type: ignore[union-attr]
    client.app.state.processing_service = processing_svc  # type: ignore[union-attr]
    return fake_llm


def test_unconfigured_llm_returns_honest_not_implemented_run(tmp_path: Path) -> None:
    cfg = _settings(tmp_path, db_name="unconfigured.db")
    app = create_app(cfg)

    with TestClient(app) as client:
        _wire_fake_services(client, cfg, llm_responder=None)
        token, ws_id = _register_and_workspace(
            client, email="nollm@example.com", ws_name="No Key Shop"
        )
        uc_resp = client.get("/api/v1/use-cases", headers={"Authorization": f"Bearer {token}"})
        assert uc_resp.status_code == 200
        assert uc_resp.json()["use_cases"][0]["intelligence_ready"] is False

        upload = client.post(
            f"/api/v1/workspaces/{ws_id}/recordings",
            headers={"Authorization": f"Bearer {token}"},
            data={"auto_transcribe": "true"},
            files={"file": ("voice.wav", build_wav_bytes(), "audio/wav")},
        )
        assert upload.status_code == 201
        rec_id = upload.json()["recording"]["recording_id"]

        exec_resp = client.post(
            f"/api/v1/workspaces/{ws_id}/use-cases/CREATE_LIST/execute",
            headers={"Authorization": f"Bearer {token}"},
            json={"recording_id": rec_id, "idempotency_key": "idem-unconfigured-1"},
        )
        assert exec_resp.status_code == 200
        body = exec_resp.json()
        assert body["run"]["status"] == "not_implemented"
        assert body["run"]["error_code"] == "INTELLIGENCE_NOT_IMPLEMENTED"
        assert body["applied_list"] is None


def test_full_voice_to_list_clarification_update_revisions_and_conflicts(tmp_path: Path) -> None:
    cfg = _settings(tmp_path, db_name="full_flow.db")
    app = create_app(cfg)

    def responder(payload: dict[str, Any], call_idx: int) -> dict[str, Any]:
        # Call 1: Initial create transcript -> request clarification
        if call_idx == 1:
            return {
                "outcome": "clarify",
                "summary": "Need milk quantity unit before creating Grocery Run list.",
                "suggested_title": None,
                "suggested_description": None,
                "operations": [],
                "clarifications": [
                    {
                        "question_id": "q_milk_unit",
                        "reason": "ambiguous_unit_or_quantity",
                        "prompt": "How much milk should be added?",
                        "target_phrase": "పాలు",
                        "allow_custom_answer": True,
                        "options": [
                            {"option_id": "opt_1l", "label": "1 liter"},
                            {"option_id": "opt_2l", "label": "2 liters"},
                        ],
                    }
                ],
            }
        # Call 2: Clarification resolved -> apply create list with regional original_name
        if call_idx == 2:
            assert len(payload["clarification_history"]) == 1
            return {
                "outcome": "apply",
                "summary": "Created Grocery Run with 2 items across 2 categories.",
                "suggested_title": "Grocery Run",
                "suggested_description": "Captured via voice",
                "operations": [
                    {
                        "op_type": "add_item",
                        "name": "Rice",
                        "original_name": "బియ్యం",
                        "category_name": "Grains",
                        "quantity": "2",
                        "unit": "kg",
                    },
                    {
                        "op_type": "add_item",
                        "name": "Milk",
                        "original_name": "పాలు",
                        "category_name": "Dairy",
                        "quantity": "1",
                        "unit": "L",
                    },
                ],
                "clarifications": [],
            }
        # Call 3: Voice incremental update against existing list
        if call_idx == 3:
            assert payload["mode"] == "update"
            assert payload["existing_list"] is not None
            return {
                "outcome": "apply",
                "summary": "Added Sugar to Grains.",
                "suggested_title": None,
                "suggested_description": None,
                "operations": [
                    {
                        "op_type": "add_item",
                        "name": "Sugar",
                        "original_name": "చక్కెర",
                        "category_name": "Grains",
                        "quantity": "1",
                        "unit": "kg",
                    }
                ],
                "clarifications": [],
            }
        # Call 4: Clarification prompt on target list (will become stale after manual edit)
        if call_idx == 4:
            return {
                "outcome": "clarify",
                "summary": "Confirm brand for Milk.",
                "suggested_title": None,
                "suggested_description": None,
                "operations": [],
                "clarifications": [
                    {
                        "question_id": "q_brand",
                        "reason": "unclear_transcript_phrase",
                        "prompt": "Which milk type?",
                        "target_phrase": "పాలు",
                        "allow_custom_answer": True,
                        "options": [{"option_id": "opt_full", "label": "Full cream"}],
                    }
                ],
            }
        # Call 5+: Used for cancellation test
        return {
            "outcome": "clarify",
            "summary": "Need confirmation before canceling test run.",
            "suggested_title": None,
            "suggested_description": None,
            "operations": [],
            "clarifications": [
                {
                    "question_id": "q_cancel",
                    "reason": "missing_action_target",
                    "prompt": "Which item?",
                    "target_phrase": None,
                    "allow_custom_answer": True,
                    "options": [],
                }
            ],
        }

    with TestClient(app) as client:
        fake_llm = _wire_fake_services(client, cfg, llm_responder=responder)
        assert fake_llm is not None

        # Unauthenticated execute rejected
        assert (
            client.post(
                "/api/v1/workspaces/ws_fake/use-cases/CREATE_LIST/execute",
                json={"recording_id": "rec_1", "idempotency_key": "k1"},
            ).status_code
            == 401
        )

        token_a, ws_a = _register_and_workspace(
            client, email="voice_user@example.com", ws_name="Home Kitchen"
        )
        token_b, _ = _register_and_workspace(
            client, email="other_user@example.com", ws_name="Other Workspace"
        )
        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # 1. Verify intelligence_ready=True now
        uc_resp = client.get("/api/v1/use-cases", headers=headers_a)
        assert uc_resp.status_code == 200
        assert uc_resp.json()["use_cases"][0]["intelligence_ready"] is True

        # 2. Upload WAV recording with auto_transcribe=true
        up1 = client.post(
            f"/api/v1/workspaces/{ws_a}/recordings",
            headers=headers_a,
            data={"auto_transcribe": "true", "language": "te-IN"},
            files={"file": ("market_note.wav", build_wav_bytes(), "audio/wav")},
        )
        assert up1.status_code == 201
        rec1_id = up1.json()["recording"]["recording_id"]

        # 3. Execute CREATE_LIST -> pauses in AWAITING_CLARIFICATION
        idem_1 = "idem-voice-create-001"
        ex1 = client.post(
            f"/api/v1/workspaces/{ws_a}/use-cases/CREATE_LIST/execute",
            headers=headers_a,
            json={"recording_id": rec1_id, "idempotency_key": idem_1},
        )
        assert ex1.status_code == 200
        ex1_body = ex1.json()
        run1 = ex1_body["run"]
        run1_id = run1["run_id"]
        assert run1["status"] == "awaiting_clarification"
        assert ex1_body["applied_list"] is None
        assert len(run1["pending_clarifications"]) == 1
        assert "execution_token" not in run1
        assert "worker_instance_id" not in run1
        assert "request_fingerprint" not in run1

        # Cross-user GET rejected
        other_get = client.get(f"/api/v1/processing-runs/{run1_id}", headers=headers_b)
        assert other_get.status_code == 404

        # 4. Same idempotency_key + identical payload -> replays run without invoking LLM
        ex1_replay = client.post(
            f"/api/v1/workspaces/{ws_a}/use-cases/CREATE_LIST/execute",
            headers=headers_a,
            json={"recording_id": rec1_id, "idempotency_key": idem_1},
        )
        assert ex1_replay.status_code == 200
        assert ex1_replay.json()["run"]["run_id"] == run1_id
        assert len(fake_llm.calls) == 1

        # Same idempotency_key + different payload -> 409 Conflict
        ex1_conflict = client.post(
            f"/api/v1/workspaces/{ws_a}/use-cases/CREATE_LIST/execute",
            headers=headers_a,
            json={"recording_id": "rec_other", "idempotency_key": idem_1},
        )
        assert ex1_conflict.status_code == 409

        # 5. Submit clarification -> applies atomically and creates list
        clar1 = client.post(
            f"/api/v1/processing-runs/{run1_id}/clarify",
            headers=headers_a,
            json={
                "answers": [
                    {
                        "question_id": "q_milk_unit",
                        "selected_option_id": "opt_1l",
                    }
                ]
            },
        )
        assert clar1.status_code == 200
        clar1_body = clar1.json()
        assert clar1_body["run"]["status"] == "applied"
        assert clar1_body["run"]["applied_revision"] == 1
        applied_list = clar1_body["applied_list"]
        assert applied_list is not None
        list_id = applied_list["list_id"]
        assert applied_list["title"] == "Grocery Run"
        assert applied_list["revision"] == 1
        assert len(applied_list["categories"]) == 2

        # 6. Upload second recording and update same target_list_id by voice
        up2 = client.post(
            f"/api/v1/workspaces/{ws_a}/recordings",
            headers=headers_a,
            data={"auto_transcribe": "true", "language": "te-IN"},
            files={"file": ("add_sugar.wav", build_wav_bytes(), "audio/wav")},
        )
        assert up2.status_code == 201
        rec2_id = up2.json()["recording"]["recording_id"]

        ex2 = client.post(
            f"/api/v1/workspaces/{ws_a}/use-cases/CREATE_LIST/execute",
            headers=headers_a,
            json={
                "recording_id": rec2_id,
                "target_list_id": list_id,
                "idempotency_key": "idem-voice-update-002",
            },
        )
        assert ex2.status_code == 200
        assert ex2.json()["run"]["status"] == "applied"
        assert ex2.json()["applied_list"]["revision"] == 2

        # Check list revisions timeline and restore revision 1
        revs_resp = client.get(f"/api/v1/lists/{list_id}/revisions", headers=headers_a)
        assert revs_resp.status_code == 200
        revs = revs_resp.json()["revisions"]
        assert len(revs) == 2
        rev1_id = next(r["revision_id"] for r in revs if r["revision_number"] == 1)

        restore_resp = client.post(
            f"/api/v1/lists/{list_id}/restore/{rev1_id}",
            headers=headers_a,
            json={"expected_revision": 2},
        )
        assert restore_resp.status_code == 200
        assert restore_resp.json()["list"]["revision"] == 3

        # 7. Stale clarification guard: start clarification against rev 3, mutate manually to rev 4
        ex3 = client.post(
            f"/api/v1/workspaces/{ws_a}/use-cases/CREATE_LIST/execute",
            headers=headers_a,
            json={
                "recording_id": rec2_id,
                "target_list_id": list_id,
                "idempotency_key": "idem-stale-check-003",
            },
        )
        assert ex3.status_code == 200
        run3_id = ex3.json()["run"]["run_id"]
        assert ex3.json()["run"]["status"] == "awaiting_clarification"

        add_manual = client.post(
            f"/api/v1/lists/{list_id}/items",
            headers=headers_a,
            json={"expected_revision": 3, "name": "Coffee", "category_name": "Beverages"},
        )
        assert add_manual.status_code == 201

        stale_clar = client.post(
            f"/api/v1/processing-runs/{run3_id}/clarify",
            headers=headers_a,
            json={"answers": [{"question_id": "q_brand", "selected_option_id": "opt_full"}]},
        )
        assert stale_clar.status_code == 409

        # Verify run3 transitioned to STALE
        run3_check = client.get(f"/api/v1/processing-runs/{run3_id}", headers=headers_a)
        assert run3_check.status_code == 200
        assert run3_check.json()["run"]["status"] == "stale"

        # 8. Start clarification run and cancel it explicitly
        ex4 = client.post(
            f"/api/v1/workspaces/{ws_a}/use-cases/CREATE_LIST/execute",
            headers=headers_a,
            json={"recording_id": rec2_id, "idempotency_key": "idem-cancel-004"},
        )
        run4_id = ex4.json()["run"]["run_id"]
        cancel_resp = client.post(f"/api/v1/processing-runs/{run4_id}/cancel", headers=headers_a)
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["run"]["status"] == "cancelled"

        # Workspace runs listing includes all 4 runs
        runs_list = client.get(
            f"/api/v1/workspaces/{ws_a}/processing-runs",
            headers=headers_a,
        )
        assert runs_list.status_code == 200
        assert len(runs_list.json()["runs"]) == 4


def test_delete_processing_run_removes_entry_and_unshared_recording(tmp_path: Path) -> None:
    cfg = _settings(tmp_path, db_name="delete_run.db")
    app = create_app(cfg)

    def responder(payload: dict[str, Any], call_idx: int) -> dict[str, Any]:
        if call_idx == 1:
            return {
                "outcome": "apply",
                "summary": "Created list.",
                "suggested_title": "Shop",
                "operations": [
                    {"op_type": "add_item", "name": "Rice", "quantity": "2", "unit": "kg"}
                ],
                "clarifications": [],
            }
        return {"outcome": "no_op", "summary": "Nothing.", "operations": [], "clarifications": []}

    with TestClient(app) as client:
        _wire_fake_services(client, cfg, llm_responder=responder)
        token, ws_id = _register_and_workspace(client, email="del@example.com", ws_name="Del Shop")
        auth = {"Authorization": f"Bearer {token}"}
        other_token, _ = _register_and_workspace(
            client, email="other@example.com", ws_name="Other Shop"
        )

        def record_and_run(key: str) -> tuple[str, dict[str, Any]]:
            upload = client.post(
                f"/api/v1/workspaces/{ws_id}/recordings",
                headers=auth,
                data={"auto_transcribe": "true"},
                files={"file": ("voice.wav", build_wav_bytes(), "audio/wav")},
            )
            assert upload.status_code == 201
            rec_id = upload.json()["recording"]["recording_id"]
            resp = client.post(
                f"/api/v1/workspaces/{ws_id}/use-cases/CREATE_LIST/execute",
                headers=auth,
                json={"recording_id": rec_id, "idempotency_key": key},
            )
            assert resp.status_code == 200
            return rec_id, resp.json()

        applied_rec, applied = record_and_run("idem-del-1")
        noop_rec, noop = record_and_run("idem-del-2")
        assert applied["run"]["status"] == "applied"
        assert noop["run"]["status"] == "no_op"
        list_id = applied["applied_list"]["list_id"]

        # Another user cannot delete someone else's entry.
        forbidden = client.delete(
            f"/api/v1/processing-runs/{noop['run']['run_id']}",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert forbidden.status_code == 404

        deleted = client.delete(f"/api/v1/processing-runs/{noop['run']['run_id']}", headers=auth)
        assert deleted.status_code == 204
        assert (
            client.get(f"/api/v1/processing-runs/{noop['run']['run_id']}", headers=auth).status_code
            == 404
        )
        assert client.get(f"/api/v1/recordings/{noop_rec}", headers=auth).status_code == 404

        runs = client.get(f"/api/v1/workspaces/{ws_id}/processing-runs", headers=auth).json()[
            "runs"
        ]
        assert [r["run_id"] for r in runs] == [applied["run"]["run_id"]]

        # Deleting an applied run keeps the list it created.
        assert (
            client.delete(
                f"/api/v1/processing-runs/{applied['run']['run_id']}", headers=auth
            ).status_code
            == 204
        )
        assert client.get(f"/api/v1/lists/{list_id}", headers=auth).status_code == 200
        assert client.get(f"/api/v1/recordings/{applied_rec}", headers=auth).status_code == 404

        missing = client.delete(f"/api/v1/processing-runs/{noop['run']['run_id']}", headers=auth)
        assert missing.status_code == 404
