"""Seed a ready-to-explore demo account through the public HTTP API.

Runs once after the voice engine is healthy (see the `demo-seed` service in
docker-compose.yml). It needs no AI keys: everything is created with the same
non-AI endpoints the app uses for typed entries, lists and form edits.

Idempotent: if the demo account can already log in, nothing is changed, so
judges' own additions are never overwritten.

    python -m voice_engine.demo_seed --base-url http://voice-engine:8000
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

DEMO_EMAIL = "demo@vakyam.app"
DEMO_PASSWORD = "VakyamDemo2026"
DEMO_NAME = "Srinivas (Demo)"
IST = timezone(timedelta(hours=5, minutes=30))


class Api:
    """Tiny JSON client that waits politely when the rate limiter says so."""

    def __init__(self, base_url: str) -> None:
        self.base = base_url.rstrip("/") + "/api/v1"
        self.client = httpx.Client(timeout=60)
        self.token: str | None = None

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        for _ in range(20):
            resp = self.client.request(method, self.base + path, headers=self._headers(), **kwargs)
            if resp.status_code == 429:
                wait = float(resp.headers.get("Retry-After", "5"))
                print(f"  rate limited, waiting {wait:.0f}s", flush=True)
                time.sleep(wait + 0.5)
                continue
            if resp.status_code >= 400:
                raise RuntimeError(f"{method} {path} -> {resp.status_code}: {resp.text[:300]}")
            return resp.json() if resp.content else {}
        raise RuntimeError(f"{method} {path}: still rate limited")

    def post(self, path: str, body: dict[str, Any] | None = None, **kw: Any) -> dict[str, Any]:
        return (
            self.call("POST", path, json=body, **kw)
            if body is not None
            else self.call("POST", path, **kw)
        )


def ist(days_ago: int, hour: int, minute: int = 0) -> str:
    """Local India time N days ago, in the format the credit book accepts."""
    moment = datetime.now(IST) - timedelta(days=days_ago)
    moment = moment.replace(hour=hour, minute=minute, second=0, microsecond=0)
    now = datetime.now(IST)
    if moment > now:  # "today" entries must not be in the future
        moment = now - timedelta(minutes=5)
    return moment.strftime("%Y-%m-%dT%H:%M")


# --------------------------------------------------------------------------- data
KHATA: list[
    tuple[str, str, str, int, int, list[tuple[str, str | None, str | None, str | None]]]
] = [
    # (customer, kind, amount, days_ago, hour, items[(name, qty, unit, price)])
    (
        "Ramu",
        "credit",
        "150",
        9,
        10,
        [("Milk", "2", "packet", "60"), ("Bread", "1", None, "40"), ("Eggs", "6", None, "50")],
    ),
    ("Lakshmi", "credit", "500", 8, 11, [("Rice", "10", "kg", "500")]),
    (
        "Suresh",
        "credit",
        "240",
        8,
        18,
        [("Sunflower oil", "1", "litre", "140"), ("Soap", "4", None, "100")],
    ),
    ("Kavya", "credit", "320", 7, 9, [("Atta", "10", "kg", "320")]),
    ("Ramu", "credit", "80", 6, 19, [("चीनी", "2", "kg", "80")]),
    ("రాజు", "credit", "90", 6, 8, [("పెరుగు", "1", "packet", "40"), ("బ్రెడ్", "1", None, "50")]),
    (
        "Mahesh",
        "credit",
        "75",
        5,
        17,
        [("Biscuits", "3", "packet", "45"), ("Tea powder", "1", "packet", "30")],
    ),
    ("Ramu", "payment", "100", 4, 20, []),
    ("Kavya", "payment", "200", 4, 12, []),
    ("Lakshmi", "payment", "500", 3, 10, []),
    ("Anjali", "payment", "300", 3, 16, []),
    (
        "Suresh",
        "credit",
        "60",
        3,
        9,
        [("Matchbox", "10", None, "20"), ("Candles", "1", "packet", "40")],
    ),
    ("Mahesh", "credit", "120", 2, 18, [("Toor dal", "1", "kg", "120")]),
    ("Ramu", "credit", "230", 2, 11, [("Rice", "5", "kg", "230")]),
    ("రాజు", "payment", "90", 2, 19, []),
    ("Lakshmi", "credit", "120", 1, 10, [("Sunflower oil", "1", "litre", "120")]),
    ("रमेश", "credit", "60", 1, 13, [("चीनी", "1", "kg", "60")]),
    ("Anjali", "credit", "180", 1, 17, [("Ghee", "500", "g", "180")]),
    ("Kavya", "credit", "95", 0, 9, [("Milk", "2", "packet", "60"), ("Curd", "1", "packet", "35")]),
    ("Ramu", "credit", "45", 0, 10, [("Thums Up", "1", "bottle", "45")]),
]

RESTOCK = [
    ("Rice", "चावल", "Grains & pulses", 25, "kg", False),
    ("Toor dal", "तूर दाल", "Grains & pulses", 10, "kg", True),
    ("Atta", "आटा", "Grains & pulses", 20, "kg", False),
    ("Sunflower oil", None, "Oil & ghee", 15, "litre", False),
    ("Ghee", "घी", "Oil & ghee", 2, "kg", True),
    ("Biscuits", None, "Snacks & drinks", 5, "box", False),
    ("Thums Up", None, "Snacks & drinks", 2, "crate", False),
    ("Bath soap", None, "Daily needs", 24, None, True),
    ("Matchboxes", None, "Daily needs", 1, "bundle", False),
]

HOME_LISTS = [
    (
        "Weekly groceries",
        "Spoken in Hindi on Sunday morning",
        [
            ("Tomatoes", "टमाटर", "Vegetables", 1, "kg", True),
            ("Onions", "प्याज़", "Vegetables", 2, "kg", False),
            ("Potatoes", "आलू", "Vegetables", 2, "kg", False),
            ("Coriander", "धनिया", "Vegetables", 1, "bunch", True),
            ("Milk", "दूध", "Dairy", 4, "packet", True),
            ("Curd", "दही", "Dairy", 1, "packet", False),
            ("Rice", "चावल", "Staples", 5, "kg", False),
            ("Sugar", "चीनी", "Staples", 1, "kg", False),
        ],
    ),
    (
        "Diwali shopping",
        "Family list, shared on WhatsApp",
        [
            ("Diyas", None, "Pooja", 24, None, True),
            ("Rangoli colours", None, "Pooja", 1, "set", False),
            ("Kaju katli", None, "Sweets", 1, "kg", False),
            ("Fairy lights", None, "Decoration", 2, None, False),
            ("Eco crackers", None, "Decoration", 1, "box", False),
        ],
    ),
    (
        "Medicine for Amma",
        "Telugu: అమ్మకు మందులు",
        [
            ("BP tablets", None, "Medicines", 1, "strip", True),
            ("Calcium tablets", None, "Medicines", 1, "bottle", False),
            ("Eye drops", None, "Medicines", 1, None, False),
        ],
    ),
]

HOUSEHOLDS = [
    (
        {
            "village": "Kondapur",
            "house_number": "12-4",
            "declared_member_count": 4,
            "ration_card_type": "BPL",
        },
        [
            {
                "name": "Ramesh",
                "relation_to_head": "HEAD",
                "sex": "M",
                "age": 42,
                "marital_status": "MARRIED",
                "education": "CLASS_10",
                "occupation": "Farmer",
                "has_aadhaar": True,
                "has_ration_card": True,
            },
            {
                "name": "Sunitha",
                "relation_to_head": "SPOUSE",
                "sex": "F",
                "age": 38,
                "marital_status": "MARRIED",
                "education": "PRIMARY",
                "occupation": "Anganwadi helper",
                "has_aadhaar": True,
            },
            {
                "name": "Priya",
                "relation_to_head": "DAUGHTER",
                "sex": "F",
                "age": 12,
                "marital_status": "NEVER_MARRIED",
                "education": "MIDDLE",
                "occupation": "Student",
                "has_aadhaar": True,
            },
            {
                "name": "Ravi",
                "relation_to_head": "SON",
                "sex": "M",
                "age": 9,
                "marital_status": "NEVER_MARRIED",
                "education": "PRIMARY",
                "occupation": "Student",
                "has_aadhaar": False,
            },
        ],
        True,
    ),
    (
        {
            "village": "Kondapur",
            "house_number": "7-1",
            "declared_member_count": 3,
            "ration_card_type": "AAY",
        },
        [
            {
                "name": "Lakshmamma",
                "relation_to_head": "HEAD",
                "sex": "F",
                "age": 67,
                "marital_status": "WIDOWED",
                "education": "NONE",
                "occupation": "Retired",
                "has_aadhaar": True,
                "has_ration_card": True,
            },
            {
                "name": "Venkatesh",
                "relation_to_head": "SON",
                "sex": "M",
                "age": 40,
                "marital_status": "MARRIED",
                "education": "CLASS_12",
                "occupation": "Auto driver",
                "has_aadhaar": True,
            },
            {
                "name": "Padma",
                "relation_to_head": "DAUGHTER_IN_LAW",
                "sex": "F",
                "age": 35,
                "marital_status": "MARRIED",
                "education": "CLASS_10",
                "occupation": "Tailor",
                "has_aadhaar": True,
            },
        ],
        True,
    ),
    # Draft on purpose: says 5 members but only 2 described -> Vakyam's follow-up questions show.
    (
        {
            "village": "Kondapur",
            "house_number": "3-9",
            "declared_member_count": 5,
            "ration_card_type": "APL",
        },
        [
            {
                "name": "Mohan",
                "relation_to_head": "HEAD",
                "sex": "M",
                "age": 50,
                "marital_status": "MARRIED",
                "education": "GRADUATE",
                "occupation": "Teacher",
                "has_aadhaar": True,
            },
            {
                "name": "Geetha",
                "relation_to_head": "SPOUSE",
                "sex": "F",
                "age": 46,
                "marital_status": "MARRIED",
                "education": "CLASS_12",
                "has_aadhaar": True,
            },
        ],
        False,
    ),
]

TAILOR = [
    (
        {"customer_name": "Arjun", "phone": "9876500011", "delivery_date": 5},
        [
            {
                "garment_type": "SHIRT",
                "quantity": 2,
                "chest": 40,
                "shoulder": 18,
                "sleeve": 24,
                "collar": 16,
                "length": 30,
                "notes": "Slim fit",
            },
            {"garment_type": "PANT", "quantity": 1, "waist": 34, "length": 40},
        ],
        True,
    ),
    (
        {"customer_name": "Meena", "phone": "9876500012", "delivery_date": 3},
        [
            {
                "garment_type": "BLOUSE",
                "quantity": 1,
                "chest": 36,
                "shoulder": 14,
                "sleeve": 10,
                "length": 15,
                "notes": "Silk, boat neck",
            },
        ],
        True,
    ),
    (
        {"customer_name": "Imran", "delivery_date": 7},
        [
            {"garment_type": "KURTA", "quantity": 1, "chest": 42, "sleeve": 25, "length": 42},
        ],
        False,
    ),
]

NUTRITION = [
    (
        {
            "mother_name": "Sunitha",
            "village": "Kondapur",
            "mobile": "9876500021",
            "ration_card": "BPL",
            "thr": "yes",
            "remarks": "Both children weighed at the centre",
        },
        [
            {"child_name": "Ravi", "age_months": 30, "weight_kg": 11.8, "vaccinated": "yes"},
            {"child_name": "Anu", "age_months": 14, "weight_kg": 8.6, "vaccinated": "yes"},
        ],
    ),
    (
        {
            "mother_name": "Padma",
            "village": "Kondapur",
            "ration_card": "AAY",
            "thr": "no",
            "remarks": "Follow up on measles dose",
        },
        [{"child_name": "Kiran", "age_months": 20, "weight_kg": 9.1, "vaccinated": "no"}],
    ),
]


# --------------------------------------------------------------------------- steps
def seed_khata(api: Api, ws: str) -> None:
    print("credit book…", flush=True)
    ids: dict[str, str] = {}  # customer name -> id, so repeat customers share one account
    for name, kind, amount, days, hour, items in KHATA:
        body: dict[str, Any] = {
            "kind": kind,
            "amount": amount,
            "taken_at": ist(days, hour),
            "items": [{"name": n, "quantity": q, "unit": u, "price": p} for n, q, u, p in items],
        }
        body.update({"customer_id": ids[name]} if name in ids else {"customer_name": name})
        res = api.post(f"/workspaces/{ws}/khata/entries", body)
        ids.setdefault(name, res["data"]["customer"]["customer_id"])
    api.call(
        "PATCH", f"/workspaces/{ws}/khata/customers/{ids['Ramu']}", json={"phone": "9876500001"}
    )
    api.post(f"/workspaces/{ws}/khata/customers/{ids['Ramu']}/share-link")


def seed_list(api: Api, ws: str, title: str, description: str | None, items: list[tuple]) -> None:
    api.post(
        f"/workspaces/{ws}/lists",
        {
            "title": title,
            "description": description,
            "items": [
                {
                    "name": n,
                    "original_name": o,
                    "category_name": c,
                    "quantity": q,
                    "unit": u,
                    "checked": ch,
                }
                for n, o, c, q, u, ch in items
            ],
        },
    )


def field_paths(definition: dict[str, Any]) -> dict[str, tuple[str, bool]]:
    """field key -> (section key, section repeats?) for any template."""
    out: dict[str, tuple[str, bool]] = {}
    for section in definition.get("sections", []):
        for f in section.get("fields", []):
            out[f["key"]] = (section["key"], bool(section.get("repeat")))
    return out


def fill_form(
    api: Api,
    ws: str,
    template_key: str,
    paths: dict[str, tuple[str, bool]],
    values: dict[str, Any],
    rows: list[dict[str, Any]],
    submit: bool,
) -> None:
    sub = api.post(f"/workspaces/{ws}/form-submissions", {"template_key": template_key})
    sid, rev = sub["submission"]["submission_id"], sub["submission"]["revision"]
    group = next((sec for sec, rep in paths.values() if rep), None)
    ops: list[dict[str, Any]] = [
        {"op_type": "set_value", "path": f"{paths[k][0]}.{k}", "value": v}
        for k, v in values.items()
        if k in paths
    ]
    ops += (
        [
            {"op_type": "add_item", "group_path": group, "client_ref": f"r{i}"}
            for i in range(len(rows))
        ]
        if group
        else []
    )
    res = api.post(f"/form-submissions/{sid}/edits", {"expected_revision": rev, "operations": ops})
    if group and rows:
        item_ids = [it["id"] for it in res["data"][group]["items"]]
        row_ops = [
            {"op_type": "set_value", "path": f"{group}[@{iid}].{k}", "value": v}
            for iid, row in zip(item_ids, rows, strict=True)
            for k, v in row.items()
            if k in paths
        ]
        res = api.post(
            f"/form-submissions/{sid}/edits",
            {"expected_revision": res["submission"]["revision"], "operations": row_ops},
        )
    if submit:
        api.post(
            f"/form-submissions/{sid}/submit",
            {"expected_revision": res["submission"]["revision"], "accept_warnings": True},
        )


def nutrition_xlsform() -> bytes:
    """A small ODK/Kobo-style XLSForm, the same format field teams already use."""
    from openpyxl import Workbook

    wb = Workbook()
    survey = wb.active
    survey.title = "survey"
    for row in [
        ("type", "name", "label"),
        ("text", "mother_name", "Mother's name"),
        ("text", "village", "Village / ward"),
        ("text", "mobile", "Mobile number"),
        ("select_one ration", "ration_card", "Ration card"),
        ("begin_repeat", "children", "Child"),
        ("text", "child_name", "Child's name"),
        ("integer", "age_months", "Age (months)"),
        ("decimal", "weight_kg", "Weight (kg)"),
        ("select_one yesno", "vaccinated", "Vaccinated?"),
        ("end_repeat", "", ""),
        ("select_one yesno", "thr", "Took take-home ration this month?"),
        ("text", "remarks", "Remarks"),
    ]:
        survey.append(row)
    choices = wb.create_sheet("choices")
    for row in [
        ("list_name", "name", "label"),
        ("ration", "APL", "APL"),
        ("ration", "BPL", "BPL"),
        ("ration", "AAY", "AAY"),
        ("yesno", "yes", "Yes"),
        ("yesno", "no", "No"),
    ]:
        choices.append(row)
    settings = wb.create_sheet("settings")
    settings.append(("form_title", "form_id"))
    settings.append(("Child Nutrition & Growth Register", "child_nutrition"))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def seed(api: Api) -> None:
    print(f"creating demo account {DEMO_EMAIL}", flush=True)
    reg = api.post(
        "/auth/register",
        {"identifier": DEMO_EMAIL, "password": DEMO_PASSWORD, "display_name": DEMO_NAME},
    )
    api.token = reg["access_token"]
    api.call(
        "PUT",
        "/auth/profile",
        json={
            "display_name": DEMO_NAME,
            "dictionary": {
                "primary_language": "en",
                "secondary_languages": ["hi", "te"],
                "speaking_style": "everyday_codemix",
                "work_domain": "retail_shop",
                "preferred_output_goal": "clean_notes",
                "speaking_environments": ["shop_floor_counter"],
                "frequent_terms": ["udhaar", "khata", "kirana"],
            },
        },
    )

    def workspace(name: str) -> str:
        return api.post("/auth/workspaces", {"name": name})["workspace"]["id"]

    # Newest workspace is listed first in the app, so create the headline one last.
    spaces = {
        n: workspace(n)
        for n in [
            "Lakshmi Tailors",
            "Anganwadi Survey – Kondapur",
            "Home Groceries",
            "Srinivas Kirana Store",
        ]
    }
    shop = spaces["Srinivas Kirana Store"]
    seed_khata(api, shop)
    seed_list(api, shop, "Restock from wholesaler", "Order for Monday's market trip", RESTOCK)

    home = spaces["Home Groceries"]
    print("lists…", flush=True)
    for title, desc, items in HOME_LISTS:
        seed_list(api, home, title, desc, items)

    survey_ws = spaces["Anganwadi Survey – Kondapur"]
    print("household surveys…", flush=True)
    templates = {
        t["key"]: t for t in api.call("GET", f"/workspaces/{survey_ws}/form-templates")["templates"]
    }
    hh = field_paths(templates["household_survey"])
    for values, members, submit in HOUSEHOLDS:
        fill_form(api, survey_ws, "household_survey", hh, values, members, submit)

    print("custom XLSForm survey…", flush=True)
    imported = api.post(
        f"/workspaces/{survey_ws}/form-templates/from-xlsform",
        files={
            "file": (
                "child_nutrition.xlsx",
                nutrition_xlsform(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    tpl = imported.get("template") or imported.get("draft") or imported
    key = tpl["key"]
    published = api.post(f"/form-templates/{key}/publish")
    pdef = published.get("template") or tpl
    np_ = field_paths(pdef.get("definition", pdef))
    for values, children in NUTRITION:
        fill_form(api, survey_ws, pdef.get("key", key), np_, values, children, True)

    tailor_ws = spaces["Lakshmi Tailors"]
    print("tailor measurements…", flush=True)
    tailor_key = next(k for k in templates if k.startswith("tailor"))
    tp = field_paths(templates[tailor_key])
    for values, garments, submit in TAILOR:
        vals = dict(values)
        vals["delivery_date"] = (
            (datetime.now(IST) + timedelta(days=values["delivery_date"])).date().isoformat()
        )
        fill_form(api, tailor_ws, tailor_key, tp, vals, garments, submit)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url", default=os.environ.get("VAKYAM_API_URL", "http://voice-engine:8000")
    )
    args = parser.parse_args()
    if os.environ.get("DEMO_SEED_ENABLED", "true").strip().lower() in {"0", "false", "no", "off"}:
        print("DEMO_SEED_ENABLED=false: skipping demo account")
        return 0
    api = Api(args.base_url)
    probe = api.client.post(
        api.base + "/auth/login", json={"identifier": DEMO_EMAIL, "password": DEMO_PASSWORD}
    )
    if probe.status_code == 200:
        print(f"demo account {DEMO_EMAIL} already exists: leaving it unchanged")
        return 0
    started = time.time()
    seed(api)
    print(f"demo account ready in {time.time() - started:.0f}s: {DEMO_EMAIL} / {DEMO_PASSWORD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
