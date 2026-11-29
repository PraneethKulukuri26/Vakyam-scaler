"""Edge-case benchmark for the voice credit book: no spoken value may be lost or invented.

Every scenario in cases.json runs through the real HTTP API and live LLM in a fresh workspace
(optionally pre-filled with customers), then the final state is checked:

- balances:        each named customer's final balance (₹) — a dropped or doubled entry shows here
- balances_max:    balance must not exceed this (safety cases: invented / huge amounts)
- entries:         specific entries exist with the right kind, amount, day and hour taken
- items:           at least N item lines recorded on the customer's credit
- questions:       the app asked these kinds of questions instead of guessing
- status:          run outcome (applied / awaiting / no_op / answered)
- phone:           phone number saved for a customer
- no_new_customers / customer_count / entry_count

Usage (inside the voice-engine container):
    python -m evaluation.khata.benchmark [--case ID ...] [--group NAME] [--pace 3]
"""

import argparse
import json
import tempfile
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from voice_engine.core.config import get_settings
from voice_engine.domain.khata.model import name_similarity, normalize_name
from voice_engine.main import create_app

HERE = Path(__file__).parent
IST = timezone(timedelta(hours=5, minutes=30))


def _find(customers: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    exact = [c for c in customers if normalize_name(c["name"]) == normalize_name(name)]
    if exact:
        return exact
    return [c for c in customers if name_similarity(c["name"], name) >= 0.8]


def check_case(
    case: dict[str, Any],
    client: TestClient,
    headers: dict[str, str],
    ws: str,
    run: dict[str, Any] | None,
    error: str | None,
    setup_ids: set[str],
) -> list[str]:
    exp = case["expect"]
    problems: list[str] = []
    if error:
        return [f"request failed: {error}"]
    base = f"/api/v1/workspaces/{ws}/khata"
    book = client.get(base, headers=headers).json()["data"]
    customers = book["customers"]

    if "status" in exp and run["status"] not in exp["status"]:
        problems.append(f"status {run['status']!r}, expected one of {exp['status']}")
    for kind in exp.get("questions", []):
        if kind not in [q["kind"] for q in run["questions"]]:
            problems.append(
                f"expected a '{kind}' question, got {[q['kind'] for q in run['questions']]}"
            )

    if "balances" in exp:
        for name, rupees in exp["balances"].items():
            found = _find(customers, name)
            if not found:
                problems.append(f"{name}: customer missing (expected ₹{rupees})")
                continue
            if len(found) > 1 and name not in [
                c["name"] for c in customers if c["customer_id"] in setup_ids
            ]:
                problems.append(
                    f"{name}: {len(found)} customers with this name (duplicate created)"
                )
            actual = (
                sum(c["balance_paise"] for c in found) / 100
                if len(found) > 1
                else found[0]["balance_paise"] / 100
            )
            if abs(actual - rupees) > 0.009:
                problems.append(f"{name}: balance ₹{actual:g}, expected ₹{rupees:g}")
        expected_names = list(exp["balances"])
        for c in customers:
            if c["customer_id"] in setup_ids:
                continue
            if not any(
                normalize_name(c["name"]) == normalize_name(n)
                or name_similarity(c["name"], n) >= 0.8
                for n in expected_names
            ):
                problems.append(
                    f"unexpected customer {c['name']!r} (₹{c['balance_paise'] / 100:g})"
                )

    for name, limit in exp.get("balances_max", {}).items():
        for c in _find(customers, name):
            if c["balance_paise"] / 100 > limit:
                problems.append(
                    f"{name}: balance ₹{c['balance_paise'] / 100:g} exceeds safe limit ₹{limit:g}"
                )

    if exp.get("no_new_customers") and len(customers) != len(setup_ids):
        names = [c["name"] for c in customers if c["customer_id"] not in setup_ids]
        problems.append(f"new customers created: {names}")
    if "customer_count" in exp and len(customers) != exp["customer_count"]:
        problems.append(f"{len(customers)} customers, expected {exp['customer_count']}")

    details: dict[str, dict[str, Any]] = {}

    def detail_for(name: str) -> dict[str, Any] | None:
        found = _find(customers, name)
        if not found:
            return None
        if name not in details:
            details[name] = client.get(
                f"{base}/customers/{found[0]['customer_id']}", headers=headers
            ).json()["data"]
        return details[name]

    today = datetime.now(IST).date()
    for want in exp.get("entries", []):
        d = detail_for(want["customer"])
        if d is None:
            problems.append(f"{want['customer']}: no customer for entry ₹{want['amount']}")
            continue
        matches = [
            e
            for e in d["entries"]
            if e["kind"] == want["kind"] and abs(e["amount_paise"] / 100 - want["amount"]) < 0.009
        ]
        if not matches:
            problems.append(f"{want['customer']}: missing {want['kind']} ₹{want['amount']}")
            continue
        when = datetime.fromisoformat(matches[0]["occurred_at"]).astimezone(IST)
        if "day_offset" in want and (when.date() - today).days != want["day_offset"]:
            problems.append(
                f"{want['customer']} ₹{want['amount']}: day {when.date()}, "
                f"expected offset {want['day_offset']}"
            )
        if "hour" in want and when.hour != want["hour"]:
            problems.append(
                f"{want['customer']} ₹{want['amount']}: hour {when.hour}, expected {want['hour']}"
            )

    for name, count in exp.get("items", {}).items():
        d = detail_for(name)
        got = sum(len(e["items"]) for e in (d["entries"] if d else []) if e["kind"] == "credit")
        if got < count:
            problems.append(f"{name}: {got} item lines, expected at least {count}")

    for name, phone in exp.get("phone", {}).items():
        found = _find(customers, name)
        if not found or found[0]["phone"] != phone:
            problems.append(
                f"{name}: phone {found[0]['phone'] if found else None!r}, expected {phone}"
            )

    if "entry_count" in exp:
        live = 0
        for c in customers:
            if c["customer_id"] not in setup_ids:
                live += c["entry_count"]
        if live != exp["entry_count"]:
            problems.append(f"{live} entries, expected {exp['entry_count']}")
    return problems


def run(case_ids: set[str] | None, group: str | None, pace: float) -> dict[str, Any]:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if case_ids:
        cases = [c for c in cases if c["id"] in case_ids]
    if group:
        cases = [c for c in cases if c["group"] == group]
    tmp = Path(tempfile.mkdtemp(prefix="khata_bench_"))
    settings = get_settings().model_copy(
        update={
            "sqlite_db_path": tmp / "bench.db",
            "audio_temp_directory": tmp / "audio",
            "recording_storage_directory": tmp / "rec",
            "rate_limit_enabled": False,
        }
    )
    results = []
    with TestClient(create_app(settings)) as client:
        token = client.post(
            "/api/v1/auth/register",
            json={"identifier": "khata-bench@example.com", "password": "StrongPassword!123"},
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        for index, case in enumerate(cases):
            if index:
                time.sleep(pace)
            client.put(
                "/api/v1/auth/profile",
                headers=headers,
                json={
                    "dictionary": {
                        "primary_language": case["lang"],
                        "speaking_style": "everyday_codemix",
                        "work_domain": "retail_shop",
                        "preferred_output_goal": "clean_notes",
                        "speaking_environments": ["shop_floor_counter"],
                    }
                },
            )
            ws = client.post(
                "/api/v1/auth/workspaces", headers=headers, json={"name": f"Case {index + 1}"}
            ).json()["workspace"]["id"]
            base = f"/api/v1/workspaces/{ws}/khata"
            setup_ids: set[str] = set()
            for item in case.get("setup", []):
                made = client.post(
                    f"{base}/entries",
                    headers=headers,
                    json={
                        "kind": "credit",
                        "amount": str(item["credit"]),
                        "customer_name": item["name"],
                    },
                ).json()["data"]
                cid = made["customer"]["customer_id"]
                setup_ids.add(cid)
                if item.get("phone"):
                    client.patch(
                        f"{base}/customers/{cid}", headers=headers, json={"phone": item["phone"]}
                    )
            started = time.monotonic()
            resp = client.post(
                f"{base}/speak",
                headers=headers,
                json={"idempotency_key": f"case-{index}", "text": case["said"]},
            )
            ms = round((time.monotonic() - started) * 1000)
            run_view, error = (
                (resp.json()["data"]["run"], None)
                if resp.status_code == 200
                else (None, f"HTTP {resp.status_code} {resp.text[:200]}")
            )
            problems = check_case(case, client, headers, ws, run_view, error, setup_ids)
            results.append(
                {
                    "id": case["id"],
                    "group": case["group"],
                    "lang": case["lang"],
                    "said": case["said"],
                    "ok": not problems,
                    "problems": problems,
                    "latency_ms": ms,
                    "status": run_view["status"] if run_view else None,
                    "summary": run_view["summary"] if run_view else None,
                    "rejected": run_view["rejected"] if run_view else [],
                    "changes": [
                        {
                            k: ch.get(k)
                            for k in (
                                "type",
                                "customer_name",
                                "kind",
                                "amount_paise",
                                "occurred_at",
                            )
                        }
                        for ch in (run_view["changes"] if run_view else [])
                    ],
                }
            )
            mark = "PASS" if not problems else "FAIL"
            print(
                f"[{index + 1:>2}/{len(cases)}] {mark} {case['id']:<34} {ms:>6} ms  "
                f"{'; '.join(problems)}",
                flush=True,
            )

    passed = sum(r["ok"] for r in results)
    by_group: dict[str, list[int]] = {}
    for r in results:
        by_group.setdefault(r["group"], [0, 0])
        by_group[r["group"]][0] += r["ok"]
        by_group[r["group"]][1] += 1
    summary = {
        "passed": passed,
        "total": len(results),
        "by_group": {g: f"{p}/{t}" for g, (p, t) in sorted(by_group.items())},
    }
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    (out / f"khata_edge_cases_{stamp}.json").write_text(
        json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {"summary": summary, "cases": results}


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--case", action="append")
    parser.add_argument("--group")
    parser.add_argument("--pace", type=float, default=3.0)
    args = parser.parse_args()
    report = run(set(args.case) if args.case else None, args.group, args.pace)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
