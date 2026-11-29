"""Credit book records and pure helpers for money and customer names.

Money is stored as integer paise so totals never drift. A positive balance means the customer
owes the shop; a negative balance is an advance the shop holds for the customer.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Any

MAX_AMOUNT_PAISE = (
    10_00_000 * 100
)  # ₹10 lakh per entry: anything bigger is almost surely a mishearing
MIN_AMOUNT_PAISE = 100  # ₹1
OVERDUE_DAYS = 30

ENTRY_KINDS = ("credit", "payment")


@dataclass(frozen=True)
class Customer:
    id: str
    workspace_id: str
    name: str
    phone: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class CustomerSummary:
    customer: Customer
    balance_paise: int
    entry_count: int
    last_entry_at: str | None
    last_payment_at: str | None


@dataclass(frozen=True)
class Entry:
    id: str
    workspace_id: str
    customer_id: str
    kind: str  # "credit" | "payment"
    amount_paise: int
    description: str | None
    source: str  # "voice" | "manual"
    source_quote: str | None
    run_id: str | None
    created_at: str
    updated_at: str
    original_amount_paise: int | None = None
    deleted_at: str | None = None
    # What was taken: [{"name", "quantity", "unit", "price_paise"}], and when (UTC ISO).
    items: list[dict[str, Any]] = field(default_factory=list)
    occurred_at: str | None = None

    @property
    def when(self) -> str:
        return self.occurred_at or self.created_at


@dataclass
class KhataRun:
    """One voice instruction: what was heard, what it planned, and what it changed."""

    id: str
    workspace_id: str
    user_id: str
    idempotency_key: str
    input_kind: str  # "voice" | "text"
    recording_id: str | None
    transcript: str
    status: str  # "applied" | "awaiting" | "no_op" | "answered" | "failed" | "undone"
    summary: str
    actions: list[dict[str, Any]] = field(default_factory=list)
    questions: list[dict[str, Any]] = field(default_factory=list)
    changes: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


def parse_amount_paise(value: Any) -> int | None:
    """Rupee amount (number or numeric text like "1,250.50") -> paise, or None if unusable."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip().replace(",", "").replace("₹", "").replace("rs", "").replace("Rs", "")
    if not text:
        return None
    try:
        rupees = Decimal(text)
    except InvalidOperation:
        return None
    paise = int((rupees * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if paise < MIN_AMOUNT_PAISE or paise > MAX_AMOUNT_PAISE:
        return None
    return paise


def format_rupees(paise: int) -> str:
    """Indian grouping: 125000000 paise -> "₹12,50,000"; keeps paise only when present."""
    negative = paise < 0
    paise = abs(paise)
    rupees, rem = divmod(paise, 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups) + "," + tail
    text = f"₹{digits}" + (f".{rem:02d}" if rem else "")
    return f"-{text}" if negative else text


# Respectful words people add to names ("Ramesh garu", "Suresh anna", "Gupta ji").
_HONORIFICS = {
    "garu",
    "gaaru",
    "gari",
    "anna",
    "annayya",
    "akka",
    "amma",
    "ayya",
    "babu",
    "bhai",
    "bhaiya",
    "bhaiyya",
    "ji",
    "sir",
    "madam",
    "uncle",
    "aunty",
    "didi",
    "sahab",
    "saab",
    "mama",
    "thatha",
    "గారు",
    "గారి",
    "అన్న",
    "అన్నయ్య",
    "అక్క",
    "బాబు",
    "మామ",
    "తాత",
    "जी",
    "भाई",
    "भैया",
    "दीदी",
    "साहब",
    "चाचा",
    "मामा",
}


def normalize_name(name: str) -> str:
    text = unicodedata.normalize("NFC", name or "").casefold()
    text = re.sub(r"[‌‍]", "", text)
    text = "".join(" " if unicodedata.category(ch)[0] in "PSZ" else ch for ch in text)
    words = [w for w in text.split() if w not in _HONORIFICS]
    return " ".join(words) if words else text.strip()


def name_similarity(a: str, b: str) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    # "Ramesh" vs "Ramesh Kumar": a full first-word match is a strong hint, not certainty.
    if na.split()[0] == nb.split()[0]:
        return max(0.9, SequenceMatcher(None, na, nb).ratio())
    return SequenceMatcher(None, na, nb).ratio()


def clean_phone(raw: Any) -> str | None:
    """Indian mobile numbers only: 10 digits starting 6-9, optional +91/0 prefix."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    return digits if re.fullmatch(r"[6-9]\d{9}", digits) else None


MAX_ITEMS_PER_ENTRY = 30
MAX_BACKDATE_DAYS = 60
IST = timezone(timedelta(hours=5, minutes=30))


def clean_items(raw: Any) -> list[dict[str, Any]]:
    """Normalize spoken items to [{"name", "quantity", "unit", "price_paise"}]; drop junk."""
    out: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        name = re.sub(r"\s+", " ", str(item.get("name") or "")).strip()[:80]
        if not name:
            continue
        quantity = item.get("quantity")
        quantity_text = None
        if quantity not in (None, "") and not isinstance(quantity, bool):
            quantity_text = str(quantity).strip()[:20]
            try:
                number = float(quantity_text)
                quantity_text = str(int(number)) if number.is_integer() else str(round(number, 3))
            except ValueError:
                pass
        unit = str(item.get("unit") or "").strip()[:20] or None
        out.append(
            {
                "name": name,
                "quantity": quantity_text,
                "unit": unit,
                "price_paise": parse_amount_paise(item.get("price")),
            }
        )
        if len(out) >= MAX_ITEMS_PER_ENTRY:
            break
    return out


def items_text(items: list[dict[str, Any]]) -> str | None:
    """Short readable line: "బియ్యం 2 kg, నూనె 1 L"."""
    parts = []
    for item in items:
        amount = " ".join(x for x in (item.get("quantity"), item.get("unit")) if x)
        parts.append(f"{item['name']} {amount}".strip())
    return ", ".join(parts)[:200] or None


def parse_spoken_time(value: Any, *, now: datetime) -> str | None:
    """Local India time from the AI ("2026-11-29T10:00") -> UTC ISO, if it is plausible.

    Times in the future (beyond a few minutes of clock drift) or older than 60 days are
    ignored, so a mishearing can never move an entry to a strange date.
    """
    text = str(value or "").strip()
    if not text:
        return None
    try:
        local = datetime.fromisoformat(text)
    except ValueError:
        return None
    if local.tzinfo is None:
        local = local.replace(tzinfo=IST)
    moment = local.astimezone(UTC)
    if moment > now + timedelta(minutes=10) or moment < now - timedelta(days=MAX_BACKDATE_DAYS):
        return None
    return moment.isoformat()
