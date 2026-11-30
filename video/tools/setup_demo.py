"""Create a fresh local demo account + workspace and seed the credit book (typed input)."""
import json, secrets, sys, httpx
import os
B = os.environ.get("VAKYAM_URL", "http://localhost:3500") + "/api/v1"
acct = {"identifier": f"srinivas.kirana.{secrets.token_hex(3)}@example.test",
        "password": "Demo-" + secrets.token_urlsafe(9), "display_name": "Srinivas"}
c = httpx.Client(timeout=120)
r = c.post(f"{B}/auth/register", json=acct); r.raise_for_status(); tok = r.json()["access_token"]
H = {"Authorization": f"Bearer {tok}"}
ws = c.post(f"{B}/auth/workspaces", headers=H, json={"name": "Srinivas Kirana Store"}).json()["workspace"]["id"]
for i, text in enumerate(["Lakshmi 500 rupees on credit, rice 5 kg",
                          "Suresh 240 rupees on credit, oil 1 litre",
                          "Ramu 150 rupees on credit, milk and bread"]):
    r = c.post(f"{B}/workspaces/{ws}/khata/speak", headers=H, json={"idempotency_key": f"seed-{secrets.token_hex(4)}-{i}", "text": text})
    print("seed", i, r.status_code, (r.json().get("data") or {}).get("run", {}).get("status") if r.status_code == 200 else r.text[:200])
c.put(f"{B}/auth/profile", headers=H, json={"display_name": "Srinivas", "dictionary": {"primary_language": "en", "secondary_languages": ["hi", "te"], "speaking_style": "everyday_codemix", "work_domain": "retail_shop", "preferred_output_goal": "clean_notes", "speaking_environments": ["shop_floor_counter"], "frequent_terms": []}}).raise_for_status()
acct.update(token=tok, workspace_id=ws)
json.dump(acct, open("tools/demo-account.json", "w"), indent=1)
book = c.get(f"{B}/workspaces/{ws}/khata", headers=H).json()["data"]
print("customers", [(x["name"], x["balance_paise"] // 100) for x in book["customers"]])
