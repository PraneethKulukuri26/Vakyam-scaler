"""Turn the AI's proposed credit-book operations into safe actions, or questions to ask first.

The AI only proposes. Everything that touches money is checked here by plain code:
- the quoted words must really be in what was said (no invented entries),
- amounts must be real numbers within limits (no "₹1 crore" mishearings),
- customer names are matched deterministically; two customers with the same name, or a name
  that is only close to an existing one, become a question instead of a guess,
- corrections and removals may only touch recent entries the AI was shown.

If anything needs a question, nothing is applied until it is answered (all or nothing).
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from voice_engine.domain.forms.quotes import quote_in_transcript
from voice_engine.domain.khata.model import (
    ENTRY_KINDS,
    MAX_AMOUNT_PAISE,
    CustomerSummary,
    Entry,
    clean_items,
    clean_phone,
    format_rupees,
    items_text,
    name_similarity,
    normalize_name,
    parse_amount_paise,
    parse_spoken_time,
)

MATCH_THRESHOLD = 0.85
MAX_OPERATIONS = 20


@dataclass
class Plan:
    actions: list[dict[str, Any]] = field(default_factory=list)
    questions: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)


def _customer_option(summary: CustomerSummary) -> dict[str, str]:
    bits = [summary.customer.name]
    if summary.balance_paise:
        bits.append(format_rupees(summary.balance_paise))
    if summary.customer.phone:
        bits.append(f"…{summary.customer.phone[-4:]}")
    return {"value": summary.customer.id, "label": " · ".join(bits)}


def _return_note(description: str | None, returned: bool) -> str | None:
    if not returned:
        return description
    return f"↩ {description}" if description else "↩"


def _said_separately(name: str, spoken: str, transcript: str) -> bool:
    """True when `name` itself was spoken (so it is a different person from `spoken`)."""
    target = normalize_name(name)
    if not target or target == normalize_name(spoken):
        return False
    words = f" {normalize_name(transcript)} "
    return f" {target} " in words or any(
        w.startswith(target) and len(w) <= len(target) + 3 for w in words.split()
    )


def _resolve_customer(
    index: int,
    op: dict[str, Any],
    customers: list[CustomerSummary],
    resolution: dict[str, Any],
    plan: Plan,
    transcript: str = "",
) -> tuple[str | None, str | None] | None:
    """Return (customer_id, new_customer_name), or None when a question was added / rejected."""
    by_id = {c.customer.id: c for c in customers}
    spoken = str(op.get("customer_name") or "").strip()[:80]

    chosen = resolution.get("customer")
    if chosen == "new":
        return None, spoken or "Customer"
    if chosen:
        if chosen in by_id:
            return chosen, None
        plan.rejected.append("The chosen customer no longer exists.")
        return None

    proposed = op.get("customer_id")
    if isinstance(proposed, str) and proposed.startswith("ask:"):
        # The AI pointed at a group of same-name customers: ask the shopkeeper which one.
        twins = [c for c in customers if normalize_name(c.customer.name) == proposed[4:]]
        if twins:
            plan.questions.append(
                {
                    "id": f"q{index}_customer",
                    "op_index": index,
                    "kind": "choose_customer",
                    "name": spoken or twins[0].customer.name,
                    "options": [_customer_option(c) for c in twins[:4]]
                    + [{"value": "new", "label": "new"}],
                }
            )
            return None
        proposed = None
    if proposed in by_id:
        target = by_id[proposed]
        # Two customers share this exact name and the speaker did not say which one.
        twins = [
            c
            for c in customers
            if normalize_name(c.customer.name) == normalize_name(target.customer.name)
        ]
        spoken_is_plain = not spoken or normalize_name(spoken) == normalize_name(
            target.customer.name
        )
        if len(twins) > 1 and spoken_is_plain:
            plan.questions.append(
                {
                    "id": f"q{index}_customer",
                    "op_index": index,
                    "kind": "choose_customer",
                    "name": target.customer.name,
                    "options": [_customer_option(c) for c in twins[:4]]
                    + [{"value": "new", "label": "new"}],
                }
            )
            return None
        return proposed, None

    if not spoken:
        plan.rejected.append("Could not tell which customer this was for.")
        return None
    matches = sorted(
        (
            c
            for c in customers
            if name_similarity(spoken, c.customer.name) >= MATCH_THRESHOLD
            and not _said_separately(c.customer.name, spoken, transcript)
        ),
        key=lambda c: -name_similarity(spoken, c.customer.name),
    )
    exact = [c for c in matches if normalize_name(c.customer.name) == normalize_name(spoken)]
    if len(exact) == 1 and len(matches) == 1:
        return exact[0].customer.id, None
    if not matches:
        return None, spoken
    plan.questions.append(
        {
            "id": f"q{index}_customer",
            "op_index": index,
            "kind": "choose_customer",
            "name": spoken,
            "options": [_customer_option(c) for c in matches[:4]]
            + [{"value": "new", "label": "new"}],
        }
    )
    return None


def plan_operations(
    operations: list[dict[str, Any]],
    *,
    transcript: str,
    customers: list[CustomerSummary],
    recent_entries: list[Entry],
    resolutions: dict[int, dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> Plan:
    plan = Plan()
    resolutions = resolutions or {}
    recent = {e.id: e for e in recent_entries}
    known_ids = {c.customer.id for c in customers}

    for index, op in enumerate(operations[:MAX_OPERATIONS]):
        if not isinstance(op, dict):
            continue
        kind = str(op.get("op_type") or "")
        resolution = resolutions.get(index, {})
        quote = str(op.get("source_quote") or "").strip()

        if kind == "ask_balance":
            cid = op.get("customer_id")
            plan.actions.append(
                {
                    "type": "ask_balance",
                    "customer_id": cid if cid in known_ids else None,
                    "op_index": index,
                }
            )
            continue

        returned = kind == "return_goods"
        if returned:
            kind = "payment"  # a return lowers what the customer owes, like a payment
        if kind not in (*ENTRY_KINDS, "correct_entry", "remove_entry", "set_phone"):
            plan.rejected.append(f"Unknown instruction '{kind}'.")
            continue
        if not quote_in_transcript(quote, transcript):
            plan.rejected.append("The quoted words are not in what was said.")
            continue

        if kind in ENTRY_KINDS:
            items = clean_items(op.get("items")) if kind == "credit" or returned else []
            amount = resolution.get("amount") or parse_amount_paise(op.get("amount"))
            raw_amount = op.get("amount")
            # No total spoken but every item has a price: the total is their sum.
            if (
                amount is None
                and raw_amount in (None, "")
                and items
                and all(i["price_paise"] for i in items)
            ):
                summed = sum(i["price_paise"] for i in items)
                amount = summed if summed <= MAX_AMOUNT_PAISE else None
            # Some items priced, some not, and the total covers only the priced ones:
            # the unpriced item would silently cost nothing. Ask for the real total instead.
            unpriced = [i for i in items if not i["price_paise"]]
            priced_sum = sum(i["price_paise"] or 0 for i in items)
            needs_total = False
            if (
                amount is not None
                and not resolution.get("amount")
                and unpriced
                and len(unpriced) < len(items)
                and amount == priced_sum
            ):
                amount = None
                needs_total = True
            if (
                amount is None
                and not needs_total
                and raw_amount not in (None, "")
                and not resolution.get("amount")
            ):
                plan.rejected.append(
                    f"The amount '{raw_amount}' looks wrong (allowed ₹1 to "
                    f"{format_rupees(MAX_AMOUNT_PAISE)})."
                )
                continue
            customer = _resolve_customer(index, op, customers, resolution, plan, transcript)
            if amount is None:
                plan.questions.append(
                    {
                        "id": f"q{index}_amount",
                        "op_index": index,
                        "kind": "amount",
                        "name": str(op.get("customer_name") or ""),
                        "entry_kind": kind,
                        "options": [],
                    }
                )
                continue
            if customer is None:
                continue
            customer_id, new_name = customer
            plan.actions.append(
                {
                    "type": "add_entry",
                    "op_index": index,
                    "kind": kind,
                    "amount_paise": amount,
                    "description": _return_note(
                        str(op.get("description") or "").strip()[:200] or items_text(items),
                        returned,
                    ),
                    "items": items,
                    "occurred_at": parse_spoken_time(op.get("taken_at"), now=now) if now else None,
                    "quote": quote[:300],
                    "customer_id": customer_id,
                    "new_customer_name": new_name,
                }
            )
            continue

        if kind in ("correct_entry", "remove_entry"):
            entry_id = str(op.get("entry_id") or "")
            if entry_id not in recent:
                plan.rejected.append("Could not tell which entry to change.")
                continue
            if kind == "remove_entry":
                partial = parse_amount_paise(op.get("amount"))
                entry = recent[entry_id]
                if partial is not None and partial < entry.amount_paise:
                    # "take off 10" on a 100 entry: lower it by 10 instead of deleting 100.
                    plan.actions.append(
                        {
                            "type": "add_entry",
                            "op_index": index,
                            "kind": "payment" if entry.kind == "credit" else "credit",
                            "amount_paise": partial,
                            "description": _return_note(entry.description, True),
                            "items": [],
                            "occurred_at": None,
                            "quote": quote[:300],
                            "customer_id": entry.customer_id,
                            "new_customer_name": None,
                        }
                    )
                    continue
                plan.actions.append(
                    {"type": "remove_entry", "entry_id": entry_id, "quote": quote[:300]}
                )
                continue
            amount = parse_amount_paise(op.get("amount"))
            if amount is None:
                plan.rejected.append("The corrected amount was not clear.")
                continue
            stated_kind = op.get("entry_kind")
            if stated_kind in ENTRY_KINDS and stated_kind != recent[entry_id].kind:
                # "paid 300, no, 400" must not edit an old credit: record the stated kind instead.
                plan.rejected.append("A correction pointed at the wrong kind of entry.")
                continue
            if amount == recent[entry_id].amount_paise:
                continue  # nothing changes
            plan.actions.append(
                {
                    "type": "correct_entry",
                    "entry_id": entry_id,
                    "amount_paise": amount,
                    "quote": quote[:300],
                }
            )
            continue

        # set_phone
        phone = clean_phone(op.get("phone"))
        if phone is None:
            plan.rejected.append("That phone number does not look like a 10-digit mobile number.")
            continue
        customer = _resolve_customer(index, op, customers, resolution, plan, transcript)
        if customer is None:
            continue
        customer_id, new_name = customer
        plan.actions.append(
            {
                "type": "set_phone",
                "op_index": index,
                "phone": phone,
                "customer_id": customer_id,
                "new_customer_name": new_name,
            }
        )

    if plan.questions:
        # All or nothing: keep the planned actions with the questions, apply none yet.
        plan.questions = plan.questions[:3]
    return plan
