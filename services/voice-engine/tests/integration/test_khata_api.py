"""Voice credit book HTTP flows with a scripted (fake) AI interpreter."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from voice_engine.application.khata.ports import KhataInterpretRequest, KhataProposal
from voice_engine.core.config import Settings
from voice_engine.main import create_app

pytestmark = pytest.mark.integration


class _ScriptedInterpreter:
    def __init__(self, script: Callable[[KhataInterpretRequest], dict[str, Any]]) -> None:
        self._script = script
        self.calls: list[KhataInterpretRequest] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def interpret(self, request: KhataInterpretRequest) -> KhataProposal:
        self.calls.append(request)
        raw = self._script(request)
        return KhataProposal(
            outcome=raw.get("outcome", "apply"),
            summary=raw.get("summary", ""),
            operations=raw.get("operations", []),
            questions=raw.get("questions", []),
        )


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        gemini_api_key=None,
        audio_temp_directory=tmp_path / "audio_tmp",
        recording_storage_directory=tmp_path / "recordings",
        sqlite_db_path=tmp_path / "khata.db",
        rate_limit_enabled=False,
    )


def _register(client: TestClient, email: str) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register", json={"identifier": email, "password": "StrongPassword!123"}
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    ws = client.post("/api/v1/auth/workspaces", headers=headers, json={"name": "Lakshmi Stores"})
    return headers, ws.json()["workspace"]["id"]


def _by_name(book: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["name"]: c for c in book["customers"]}


def _script(request: KhataInterpretRequest) -> dict[str, Any]:
    ids = {c["name"]: c["customer_id"] for c in request.customers}
    t = request.transcript
    if t.startswith("Ramesh"):
        return {
            "summary": "Ramesh 120 credit, Lakshmi paid 500",
            "operations": [
                {
                    "op_type": "credit",
                    "customer_id": ids.get("Ramesh"),
                    "customer_name": "Ramesh",
                    "amount": 120,
                    "description": "rice 2kg",
                    "source_quote": "Ramesh 2 kg rice 120 udhaar",
                },
                {
                    "op_type": "credit",
                    "customer_id": ids.get("Lakshmi"),
                    "customer_name": "Lakshmi",
                    "amount": 800,
                    "source_quote": "Lakshmi 800 udhaar",
                },
                {
                    "op_type": "payment",
                    "customer_id": ids.get("Lakshmi"),
                    "customer_name": "Lakshmi",
                    "amount": 500,
                    "source_quote": "Lakshmi paid 500",
                },
            ],
        }
    if t.startswith("no"):
        newest = request.recent_entries[0]
        return {
            "operations": [
                {
                    "op_type": "correct_entry",
                    "entry_id": newest["entry_id"],
                    "amount": 150,
                    "source_quote": "not 500, 150",
                }
            ]
        }
    if t.startswith("Ravi"):
        return {
            "operations": [
                {
                    "op_type": "credit",
                    "customer_name": "Ravi",
                    "amount": None,
                    "source_quote": "Ravi took rice and oil",
                }
            ]
        }
    if t.startswith("how much"):
        return {"operations": [{"op_type": "ask_balance", "customer_id": None}]}
    return {"outcome": "no_op", "summary": "Nothing about the book.", "questions": ["Who took it?"]}


def test_voice_credit_book_end_to_end(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        interpreter = _ScriptedInterpreter(_script)
        app.state.khata_service._interpreter = interpreter
        headers, ws = _register(client, "khata@example.com")
        other, other_ws = _register(client, "other@example.com")
        base = f"/api/v1/workspaces/{ws}/khata"

        empty = client.get(base, headers=headers).json()["data"]
        assert empty["customers"] == [] and empty["totals"]["outstanding_paise"] == 0

        said = "Ramesh 2 kg rice 120 udhaar. Lakshmi 800 udhaar. Lakshmi paid 500"
        resp = client.post(
            f"{base}/speak", headers=headers, json={"idempotency_key": "k1", "text": said}
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        run = data["run"]
        assert run["status"] == "applied"
        # One new customer per spoken name, even with two entries in one sentence.
        customers = _by_name(data["book"])
        assert set(customers) == {"Ramesh", "Lakshmi"}
        assert customers["Ramesh"]["balance_paise"] == 12000
        assert customers["Lakshmi"]["balance_paise"] == 30000
        assert data["book"]["totals"]["outstanding_paise"] == 42000
        assert data["book"]["totals"]["today_credit_paise"] == 92000
        assert data["book"]["totals"]["today_payment_paise"] == 50000
        assert {c["customer_name"] for c in run["changes"]} == {"Ramesh", "Lakshmi"}

        # Same request again: nothing doubles, the AI is not called again.
        again = client.post(
            f"{base}/speak", headers=headers, json={"idempotency_key": "k1", "text": said}
        )
        assert again.json()["data"]["book"]["totals"]["outstanding_paise"] == 42000
        assert len(interpreter.calls) == 1

        # Correction of the newest entry (Lakshmi's payment 500 -> 150).
        fix = client.post(
            f"{base}/speak",
            headers=headers,
            json={"idempotency_key": "k2", "text": "no not 500, 150"},
        ).json()["data"]
        assert _by_name(fix["book"])["Lakshmi"]["balance_paise"] == 65000
        lakshmi_id = _by_name(fix["book"])["Lakshmi"]["customer_id"]
        detail = client.get(f"{base}/customers/{lakshmi_id}", headers=headers).json()["data"]
        payment = next(e for e in detail["entries"] if e["kind"] == "payment")
        assert payment["amount_paise"] == 15000 and payment["original_amount_paise"] == 50000
        assert "Lakshmi Stores" in detail["reminder_text"] and "₹650" in detail["reminder_text"]

        # Undo the correction.
        undone = client.post(f"{base}/runs/{fix['run']['run_id']}/undo", headers=headers).json()[
            "data"
        ]
        assert _by_name(undone["book"])["Lakshmi"]["balance_paise"] == 30000
        assert (
            client.post(f"{base}/runs/{fix['run']['run_id']}/undo", headers=headers).status_code
            == 409
        )

        # Missing amount -> question -> answer -> applied.
        ask = client.post(
            f"{base}/speak",
            headers=headers,
            json={"idempotency_key": "k3", "text": "Ravi took rice and oil"},
        ).json()["data"]["run"]
        assert ask["status"] == "awaiting" and ask["questions"][0]["kind"] == "amount"
        assert "Ravi" not in _by_name(
            client.get(base, headers=headers).json()["data"]
        )  # nothing applied yet
        bad = client.post(
            f"{base}/runs/{ask['run_id']}/answer",
            headers=headers,
            json={"answers": [{"question_id": ask["questions"][0]["id"], "value": "abc"}]},
        )
        assert bad.json()["error"]["code"] == "KHATA_ANSWER_INVALID"
        ok = client.post(
            f"{base}/runs/{ask['run_id']}/answer",
            headers=headers,
            json={"answers": [{"question_id": ask["questions"][0]["id"], "value": "340"}]},
        ).json()["data"]
        assert ok["run"]["status"] == "applied"
        assert _by_name(ok["book"])["Ravi"]["balance_paise"] == 34000

        # Balance question by voice.
        bal = client.post(
            f"{base}/speak",
            headers=headers,
            json={"idempotency_key": "k4", "text": "how much do people owe"},
        ).json()["data"]["run"]
        assert bal["status"] == "answered"
        assert [b["name"] for b in bal["balances"]] == ["Ravi", "Lakshmi", "Ramesh"]

        # Nothing about the book -> no_op with the AI's follow-up question.
        noop = client.post(
            f"{base}/speak",
            headers=headers,
            json={"idempotency_key": "k5", "text": "hello can you hear me"},
        ).json()["data"]["run"]
        assert noop["status"] == "no_op" and noop["questions"][0]["kind"] == "speak"

        # Manual entry, phone, edit, delete.
        ramesh_id = _by_name(ok["book"])["Ramesh"]["customer_id"]
        manual = client.post(
            f"{base}/entries",
            headers=headers,
            json={"kind": "payment", "amount": "100", "customer_id": ramesh_id},
        )
        assert (
            manual.status_code == 201 and manual.json()["data"]["customer"]["balance_paise"] == 2000
        )
        phone = client.patch(
            f"{base}/customers/{ramesh_id}", headers=headers, json={"phone": "+91 98480 22338"}
        ).json()["data"]
        assert phone["customer"]["phone"] == "9848022338"
        assert (
            client.patch(
                f"{base}/customers/{ramesh_id}", headers=headers, json={"phone": "123"}
            ).json()["error"]["code"]
            == "KHATA_INVALID_PHONE"
        )
        entry_id = manual.json()["data"]["entries"][0]["entry_id"]
        edited = client.patch(
            f"{base}/entries/{entry_id}", headers=headers, json={"amount": "120"}
        ).json()["data"]
        assert edited["customer"]["balance_paise"] == 0 and edited["reminder_text"] is None
        removed = client.delete(f"{base}/entries/{entry_id}", headers=headers).json()["data"]
        assert removed["customer"]["balance_paise"] == 12000

        # Privacy: another shop cannot see or touch this book.
        assert client.get(base, headers=other).status_code == 404
        assert (
            client.get(
                f"/api/v1/workspaces/{other_ws}/khata/customers/{ramesh_id}", headers=other
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/api/v1/workspaces/{other_ws}/khata/entries/{entry_id}", headers=other
            ).status_code
            == 404
        )

        # Delete a customer and their entries.
        assert client.delete(f"{base}/customers/{ramesh_id}", headers=headers).status_code == 204
        assert "Ramesh" not in _by_name(client.get(base, headers=headers).json()["data"])


def test_same_name_customers_are_asked_not_guessed(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        headers, ws = _register(client, "twins@example.com")
        base = f"/api/v1/workspaces/{ws}/khata"
        for phone in ("9848000001", "9848000002"):
            made = client.post(
                f"{base}/entries",
                headers=headers,
                json={"kind": "credit", "amount": "100", "customer_name": "Ramesh"},
            ).json()["data"]
            client.patch(
                f"{base}/customers/{made['customer']['customer_id']}",
                headers=headers,
                json={"phone": phone},
            )
        book = client.get(base, headers=headers).json()["data"]
        assert [c["name"] for c in book["customers"]] == ["Ramesh", "Ramesh"]
        first_id = next(c["customer_id"] for c in book["customers"] if c["phone"] == "9848000001")

        app.state.khata_service._interpreter = _ScriptedInterpreter(
            lambda r: {
                "operations": [
                    {
                        "op_type": "payment",
                        "customer_id": first_id,
                        "customer_name": "Ramesh",
                        "amount": 50,
                        "source_quote": "Ramesh paid 50",
                    }
                ]
            }
        )
        run = client.post(
            f"{base}/speak",
            headers=headers,
            json={"idempotency_key": "t1", "text": "Ramesh paid 50"},
        ).json()["data"]["run"]
        assert run["status"] == "awaiting"
        question = run["questions"][0]
        assert question["kind"] == "choose_customer" and question["prompt"] == "Which Ramesh?"
        labels = [o["label"] for o in question["options"]]
        assert any("…0002" in label for label in labels) and labels[-1] == "New customer"
        second_id = next(o["value"] for o in question["options"] if "…0002" in o["label"])
        done = client.post(
            f"{base}/runs/{run['run_id']}/answer",
            headers=headers,
            json={"answers": [{"question_id": question["id"], "value": second_id}]},
        ).json()["data"]
        balances = {c["customer_id"]: c["balance_paise"] for c in done["book"]["customers"]}
        assert balances[second_id] == 5000 and balances[first_id] == 10000


def test_voice_needs_ai_configured(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path))) as client:
        headers, ws = _register(client, "noai@example.com")
        resp = client.post(
            f"/api/v1/workspaces/{ws}/khata/speak",
            headers=headers,
            json={"idempotency_key": "x", "text": "Ramesh 10"},
        )
        assert resp.status_code == 503


def test_item_log_by_day(tmp_path: Path) -> None:
    from datetime import datetime, timedelta, timezone

    app = create_app(_settings(tmp_path))
    ist = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(ist)
    yesterday_evening = (
        (now_ist - timedelta(days=1)).replace(hour=18, minute=0).strftime("%Y-%m-%dT%H:%M")
    )
    with TestClient(app) as client:
        headers, ws = _register(client, "log@example.com")
        base = f"/api/v1/workspaces/{ws}/khata"
        made = client.post(
            f"{base}/entries",
            headers=headers,
            json={
                "kind": "credit",
                "amount": "300",
                "customer_name": "Ramesh",
                "items": [
                    {"name": "rice", "quantity": "2", "unit": "kg", "price": "120"},
                    {"name": "oil", "quantity": "1", "unit": "L", "price": "180"},
                ],
            },
        ).json()["data"]
        entry = made["entries"][0]
        assert [i["name"] for i in entry["items"]] == ["rice", "oil"]
        assert entry["description"] == "rice 2 kg, oil 1 L"
        cid = made["customer"]["customer_id"]
        client.post(
            f"{base}/entries",
            headers=headers,
            json={
                "kind": "credit",
                "amount": "60",
                "customer_name": "Lakshmi",
                "items": [{"name": "rice", "quantity": "1", "unit": "kg"}],
            },
        )
        client.post(
            f"{base}/entries",
            headers=headers,
            json={"kind": "payment", "amount": "100", "customer_id": cid},
        )
        old = client.post(
            f"{base}/entries",
            headers=headers,
            json={
                "kind": "credit",
                "amount": "40",
                "customer_id": cid,
                "items": [{"name": "soap"}],
                "taken_at": yesterday_evening,
            },
        ).json()["data"]
        # History is ordered by when it was taken: yesterday's soap is last.
        assert old["entries"][-1]["items"][0]["name"] == "soap"

        today = client.get(f"{base}/log", headers=headers).json()["data"]
        assert today["is_today"] and today["totals"]["entry_count"] == 3
        assert (
            today["totals"]["credit_paise"] == 36000 and today["totals"]["payment_paise"] == 10000
        )
        assert [e["customer_name"] for e in today["entries"]] == ["Ramesh", "Lakshmi", "Ramesh"]
        rice = next(t for t in today["item_totals"] if t["name"] == "rice")
        assert rice["quantity"] == "3" and rice["unit"] == "kg" and rice["times"] == 2
        assert today["days"][0]["count"] == 3 and today["days"][1]["count"] == 1

        day_before = (now_ist - timedelta(days=1)).date().isoformat()
        log = client.get(f"{base}/log", headers=headers, params={"date": day_before}).json()["data"]
        assert [e["items"][0]["name"] for e in log["entries"]] == ["soap"]
        assert log["entries"][0]["occurred_at"].startswith(
            (now_ist - timedelta(days=1)).replace(hour=12, minute=30).strftime("%Y-%m-%dT%H:%M")
        )
        bad = client.get(f"{base}/log", headers=headers, params={"date": "29-11-2026"})
        assert bad.json()["error"]["code"] == "KHATA_INVALID_DATE"


def test_acknowledgement_link_shows_only_that_customer(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        headers, ws = _register(client, "links@example.com")
        other, _ = _register(client, "stranger@example.com")
        base = f"/api/v1/workspaces/{ws}/khata"
        ramesh = client.post(
            f"{base}/entries",
            headers=headers,
            json={
                "kind": "credit",
                "amount": "300",
                "customer_name": "Ramesh",
                "items": [{"name": "rice", "quantity": "2", "unit": "kg", "price": "120"}],
            },
        ).json()["data"]["customer"]["customer_id"]
        client.patch(f"{base}/customers/{ramesh}", headers=headers, json={"phone": "9848022338"})
        lakshmi = client.post(
            f"{base}/entries",
            headers=headers,
            json={"kind": "credit", "amount": "999", "customer_name": "Lakshmi"},
        ).json()["data"]["customer"]["customer_id"]

        link_url = f"{base}/customers/{ramesh}/share-link"
        assert client.get(link_url, headers=headers).json()["link"] is None
        link = client.post(link_url, headers=headers).json()["link"]
        token = link["token"]
        assert len(token) >= 30 and link["view_count"] == 0
        assert client.post(link_url, headers=headers).json()["link"]["token"] == token  # same link

        # Anyone with the link, no login: only Ramesh's account, no ids, phone masked.
        resp = client.get(f"/api/v1/public/khata/{token}")
        assert resp.status_code == 200
        assert resp.headers["cache-control"] == "no-store"
        assert "noindex" in resp.headers["x-robots-tag"]
        data = resp.json()["data"]
        assert data["shop_name"] == "Lakshmi Stores"
        assert data["customer"] == {"name": "Ramesh", "phone": "••••••2338", "balance_paise": 30000}
        assert [e["items"][0]["name"] for e in data["entries"]] == ["rice"]
        text = resp.text
        for secret in (ramesh, lakshmi, ws, 'Lakshmi"', "9848022338", "999"):
            assert secret not in text

        # It is live: a new payment shows up without a new link, and views are counted.
        client.post(
            f"{base}/entries",
            headers=headers,
            json={"kind": "payment", "amount": "100", "customer_id": ramesh},
        )
        assert (
            client.get(f"/api/v1/public/khata/{token}").json()["data"]["customer"]["balance_paise"]
            == 20000
        )
        assert client.get(link_url, headers=headers).json()["link"]["view_count"] == 2

        # Other users cannot see or create links for this customer.
        assert client.get(link_url, headers=other).status_code == 404
        assert client.post(link_url, headers=other).status_code == 404

        # Bad and guessed tokens look the same as stopped ones.
        for bad in ("short", "x" * 40, "../../etc/passwd"):
            r = client.get(f"/api/v1/public/khata/{bad}")
            assert r.status_code == 404

        # Stop the link: it dies immediately; a new link is different.
        assert client.delete(link_url, headers=headers).status_code == 204
        dead = client.get(f"/api/v1/public/khata/{token}")
        assert dead.status_code == 404 and dead.json()["error"]["code"] == "KHATA_LINK_NOT_FOUND"
        fresh = client.post(link_url, headers=headers).json()["link"]["token"]
        assert fresh != token and client.get(f"/api/v1/public/khata/{fresh}").status_code == 200

        # Deleting the customer kills their link too.
        client.delete(f"{base}/customers/{ramesh}", headers=headers)
        assert client.get(f"/api/v1/public/khata/{fresh}").status_code == 404
