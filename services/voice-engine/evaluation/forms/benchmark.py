"""Field-accuracy benchmark for voice form filling.

Runs every narrated case in ``cases.json`` through the real HTTP API (live LLM, temporary
database) and scores the final form against hand-written expected values.

Metrics
- field recall:     expected values that ended up correct / all expected values
- field precision:  correct values / all values the system wrote (extras count against it)
- member count:     cases where the number of people matches exactly
- hallucinations:   values written into fields the speaker never mentioned (``must_be_empty``)

Fields listed under ``optional`` are ignored (reasonable people could disagree on them).

Usage (inside the voice-engine container, where the LLM key is configured):
    python -m evaluation.forms.benchmark [--case ID] [--pace 4] [--out evaluation/forms/results]
"""

import argparse
import json
import re
import tempfile
import time
import unicodedata
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from voice_engine.core.config import Settings
from voice_engine.main import create_app

HERE = Path(__file__).parent


def _norm(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int | float):
        return round(float(value), 2)
    text = unicodedata.normalize("NFC", str(value)).casefold()
    text = re.sub(r"[‌‍]", "", text)
    text = "".join(ch for ch in text if not unicodedata.category(ch).startswith(("P", "Z")))
    try:
        return round(float(text), 2)
    except ValueError:
        return text


def _equal(expected: Any, actual: Any) -> bool:
    e, a = _norm(expected), _norm(actual)
    if isinstance(e, str) and isinstance(a, str) and len(e) > 4:
        return e == a or SequenceMatcher(None, e, a).ratio() >= 0.85
    return e == a


def _values(container: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for key, cell in (container.get("values") or {}).items():
        value = cell.get("value") if isinstance(cell, dict) else cell
        if value not in (None, "", []):
            out[key] = value
    return out


def _states(data: dict[str, Any]) -> dict[str, str]:
    """Non-filled value states (conflict, unknown, ...) to explain misses in the report."""
    out = {}
    for section, sec in data.items():
        containers = [(section, sec)] + [
            (f"{section}.{i}", item) for i, item in enumerate(sec.get("items", []) or [])
        ]
        for path, container in containers:
            for key, cell in (container.get("values") or {}).items():
                if isinstance(cell, dict) and cell.get("state") not in (None, "filled", "inferred"):
                    out[f"{path}.{key}"] = cell.get("state")
    return out


def _is_optional(path: str, optional: set[str]) -> bool:
    return path in optional or re.sub(r"\.\d+\.", ".*.", path) in optional


def _match_members(expected: list[dict], actual: list[dict]) -> list[tuple[dict, dict | None]]:
    """Pair expected people with produced people by name similarity (then by order)."""
    remaining = list(range(len(actual)))
    pairs: list[tuple[dict, dict | None]] = []
    for exp in expected:
        best, best_score = None, 0.0
        for i in remaining:
            score = SequenceMatcher(
                None, _norm(exp.get("name", "")), _norm(actual[i].get("name", ""))
            ).ratio()
            if score > best_score:
                best, best_score = i, score
        if best is not None and best_score >= 0.6:
            remaining.remove(best)
            pairs.append((exp, actual[best]))
        else:
            pairs.append((exp, None))
    for i in remaining:  # extra people the system invented or split
        pairs.append(({}, actual[i]))
    return pairs


def score_case(case: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    optional = set(case.get("optional", []))
    must_be_empty = set(case.get("must_be_empty", []))
    expected = case["expect"]
    correct = written = expected_total = 0
    errors: list[str] = []
    hallucinations: list[str] = []

    def compare(path: str, exp_values: dict, act_values: dict) -> None:
        nonlocal correct, written, expected_total
        for key, exp in exp_values.items():
            fpath = f"{path}.{key}"
            if _is_optional(fpath, optional):
                continue
            expected_total += 1
            if key in act_values and _equal(exp, act_values[key]):
                correct += 1
            else:
                errors.append(f"{fpath}: expected {exp!r}, got {act_values.get(key)!r}")
        for key, act in act_values.items():
            fpath = f"{path}.{key}"
            if _is_optional(fpath, optional):
                continue
            written += 1
            if key not in exp_values:
                pattern = re.sub(r"\.\d+\.", ".*.", fpath)
                if fpath in must_be_empty or pattern in must_be_empty:
                    hallucinations.append(f"{fpath} = {act!r}")
                else:
                    errors.append(f"{fpath}: unexpected value {act!r}")

    for section, exp in expected.items():
        sec = data.get(section) or {}
        if isinstance(exp, list):
            actual_items = [_values(item) for item in sec.get("items", [])]
            for index, (exp_member, act_member) in enumerate(_match_members(exp, actual_items)):
                if act_member is None:
                    errors.append(f"{section}.{index}: person {exp_member.get('name')!r} missing")
                    expected_total += sum(
                        1
                        for k in exp_member
                        if not _is_optional(f"{section}.{index}.{k}", optional)
                    )
                    continue
                compare(f"{section}.{index}", exp_member, act_member)
        else:
            compare(section, exp, _values(sec))

    members_expected = len(expected.get("members", []))
    members_actual = len((data.get("members") or {}).get("items", []))
    return {
        "correct": correct,
        "written": written,
        "expected": expected_total,
        "member_count_ok": members_expected == members_actual,
        "members_expected": members_expected,
        "members_actual": members_actual,
        "hallucinations": hallucinations,
        "errors": errors,
    }


def run(case_ids: set[str] | None, pace: float, out_dir: Path) -> dict[str, Any]:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if case_ids:
        cases = [c for c in cases if c["id"] in case_ids]
    tmp = Path(tempfile.mkdtemp(prefix="form_bench_"))
    settings = Settings(
        sqlite_db_path=tmp / "bench.db",
        audio_temp_directory=tmp / "audio",
        recording_storage_directory=tmp / "recordings",
        rate_limit_enabled=False,
    )
    results = []
    with TestClient(create_app(settings)) as client:
        for index, case in enumerate(cases):
            reg = client.post(
                "/api/v1/auth/register",
                json={"identifier": f"bench{index}@example.com", "password": "StrongPassword!123"},
            )
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
            profile = client.put(
                "/api/v1/auth/profile",
                headers=headers,
                json={
                    "dictionary": {
                        "primary_language": case["language"],
                        "speaking_style": "everyday_codemix",
                        "work_domain": "field_operations",
                        "preferred_output_goal": "structured_forms",
                        "speaking_environments": ["outdoor_field"],
                    }
                },
            )
            if profile.status_code != 200:
                print(f"  (profile not saved: {profile.status_code} {profile.text[:160]})")
            ws = client.post(
                "/api/v1/auth/workspaces", headers=headers, json={"name": "bench"}
            ).json()
            ws_id = ws["workspace"]["id"]
            created = client.post(
                f"/api/v1/workspaces/{ws_id}/form-submissions",
                headers=headers,
                json={"template_key": case["template"]},
            ).json()
            sid = created["submission"]["submission_id"]
            view: dict[str, Any] = created
            latencies = []
            failure = None
            for turn_no, text in enumerate(case["turns"]):
                if index or turn_no:
                    time.sleep(pace)
                started = time.monotonic()
                resp = client.post(
                    f"/api/v1/form-submissions/{sid}/fill",
                    headers=headers,
                    json={"idempotency_key": f"{case['id']}-{turn_no}", "text": text},
                )
                latencies.append(round((time.monotonic() - started) * 1000))
                if resp.status_code != 200:
                    failure = f"turn {turn_no}: HTTP {resp.status_code} {resp.text[:200]}"
                    break
                view = resp.json()
            scored = score_case(case, view.get("data") or {})
            scored.update(
                id=case["id"],
                language=case["language"],
                turns=len(case["turns"]),
                latency_ms=latencies,
                failure=failure,
                questions=[q.get("prompt") for q in view.get("questions", [])],
                states=_states(view.get("data") or {}),
            )
            results.append(scored)
            status = "FAIL" if failure else f"{scored['correct']}/{scored['expected']}"
            print(
                f"[{index + 1}/{len(cases)}] {case['id']:<20} {status:<8} {latencies} ms",
                flush=True,
            )

    summary = summarize(results)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    (out_dir / f"forms_benchmark_{stamp}.json").write_text(
        json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / f"forms_benchmark_{stamp}.md").write_text(
        to_markdown(summary, results), encoding="utf-8"
    )
    return {"summary": summary, "cases": results}


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    def agg(rows: list[dict[str, Any]]) -> dict[str, Any]:
        correct = sum(r["correct"] for r in rows)
        written = sum(r["written"] for r in rows)
        expected = sum(r["expected"] for r in rows)
        latencies = sorted(ms for r in rows for ms in r["latency_ms"])
        return {
            "cases": len(rows),
            "field_recall": round(correct / expected, 3) if expected else None,
            "field_precision": round(correct / written, 3) if written else None,
            "member_count_accuracy": round(sum(r["member_count_ok"] for r in rows) / len(rows), 3)
            if rows
            else None,
            "hallucinated_values": sum(len(r["hallucinations"]) for r in rows),
            "failed_requests": sum(1 for r in rows if r["failure"]),
            "median_latency_ms": latencies[len(latencies) // 2] if latencies else None,
        }

    by_language = {}
    for lang in sorted({r["language"] for r in results}):
        by_language[lang] = agg([r for r in results if r["language"] == lang])
    return {"overall": agg(results), "by_language": by_language}


def to_markdown(summary: dict[str, Any], results: list[dict[str, Any]]) -> str:
    lines = ["# Voice form filling — field accuracy", ""]
    lines.append(
        "| Scope | Cases | Field recall | Field precision | Member count "
        "| Hallucinated | Median latency |"
    )
    lines.append("|---|---|---|---|---|---|---|")
    rows = [("overall", summary["overall"]), *summary["by_language"].items()]
    for name, s in rows:
        lines.append(
            f"| {name} | {s['cases']} | {s['field_recall']} | {s['field_precision']} | "
            f"{s['member_count_accuracy']} | {s['hallucinated_values']} | "
            f"{s['median_latency_ms']} ms |"
        )
    lines += ["", "## Per case", ""]
    for r in results:
        lines.append(f"### {r['id']} ({r['language']}) — {r['correct']}/{r['expected']} correct")
        if r["failure"]:
            lines.append(f"- request failed: {r['failure']}")
        for e in r["errors"]:
            lines.append(f"- {e}")
        for h in r["hallucinations"]:
            lines.append(f"- hallucinated: {h}")
        if r.get("states"):
            lines.append(f"- value states: {r['states']}")
        if r["questions"]:
            lines.append(f"- follow-up questions: {r['questions']}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--case", action="append", help="Run only this case id (repeatable).")
    parser.add_argument(
        "--pace", type=float, default=4.0, help="Seconds between LLM calls (rate limits)."
    )
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    report = run(set(args.case) if args.case else None, args.pace, args.out)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
