"""Voice credit book service: speak "Ramesh 120 udhaar" and the customer's balance updates.

Flow for one voice instruction:
1. get the words (recording transcript or typed text),
2. the AI proposes operations using the customer list and recent entries,
3. plain code checks every operation (planner) and either applies all of them in one
   transaction or asks a question first (which Ramesh? how much?),
4. the run is saved with its change log, so it can be shown as proof and undone.
"""

import asyncio
import logging
import re
import secrets
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from voice_engine.application.auth.dto import StoredUser
from voice_engine.application.auth.ports import UserAuthRepository
from voice_engine.application.khata.ports import (
    KhataInterpreter,
    KhataInterpretRequest,
    KhataRepository,
)
from voice_engine.application.processing.dto import select_succeeded_attempt
from voice_engine.application.recordings.service import RecordingService
from voice_engine.core.errors import (
    ApplicationError,
    ConflictError,
    RequestTimeoutError,
    ScalarBaseError,
)
from voice_engine.domain.khata.model import (
    ENTRY_KINDS,
    OVERDUE_DAYS,
    CustomerSummary,
    Entry,
    KhataRun,
    clean_items,
    clean_phone,
    format_rupees,
    items_text,
    normalize_name,
    parse_amount_paise,
    parse_spoken_time,
)
from voice_engine.domain.khata.planner import plan_operations
from voice_engine.domain.recordings.exceptions import RecordingNotFoundError
from voice_engine.use_cases.llm_exceptions import LLMUnavailableError

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
MAX_TEXT_INPUT = 2000
CONTEXT_CUSTOMERS = 150
CONTEXT_ENTRIES = 15


_TOKEN_SHAPE = re.compile(r"^[A-Za-z0-9_-]{20,64}$")


class KhataLinkNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            "This link is not available. Please ask the shop for a new link.",
            error_code="KHATA_LINK_NOT_FOUND",
            status_code=404,
        )


def _link_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "token": row["token"],
        "created_at": row["created_at"],
        "view_count": int(row["view_count"]),
        "last_viewed_at": row["last_viewed_at"],
    }


def _mask_phone(phone: str | None) -> str | None:
    return f"••••••{phone[-4:]}" if phone else None


def _customer_context(summaries: list[CustomerSummary]) -> list[dict[str, Any]]:
    """Customers for the AI. Several customers with the same name become one "ask:" choice,
    so the AI never has to pick between them (and never drops the amount to ask itself)."""
    groups: dict[str, list[CustomerSummary]] = {}
    for s in summaries:
        groups.setdefault(normalize_name(s.customer.name), []).append(s)
    out: list[dict[str, Any]] = []
    for key, members in groups.items():
        if len(members) == 1:
            s = members[0]
            out.append(
                {
                    "customer_id": s.customer.id,
                    "name": s.customer.name,
                    "phone_last4": s.customer.phone[-4:] if s.customer.phone else None,
                    "balance_rupees": s.balance_paise / 100,
                }
            )
        else:
            out.append(
                {
                    "customer_id": f"ask:{key}",
                    "name": members[0].customer.name,
                    "note": (
                        f"{len(members)} customers share this name; "
                        "use this id, the app asks which"
                    ),
                }
            )
    return out


class KhataIntelligenceUnavailableError(LLMUnavailableError):
    """No AI provider is configured; maps to HTTP 503."""

    def __init__(self) -> None:
        super().__init__("Credit book intelligence is not configured on the server.")
        self.error_code = "INTELLIGENCE_NOT_CONFIGURED"


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime | None = None) -> str:
    return (dt or _now()).isoformat()


def _ist_midnight_utc_iso() -> str:
    now_ist = _now().astimezone(IST)
    midnight = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(UTC).isoformat()


_TEXT = {
    "en": {
        "which": "Which {name}?",
        "new": "New customer",
        "amount_credit": "How much did {name} take? (₹)",
        "amount_payment": "How much did {name} pay? (₹)",
        "reminder": (
            "Hello {name}, your balance at {shop} is {amount}. "
            "Please pay when convenient. Thank you 🙏"
        ),
    },
    "te": {
        "which": "ఏ {name}?",
        "new": "కొత్త కస్టమర్",
        "amount_credit": "{name} ఎంత అప్పు తీసుకున్నారు? (₹)",
        "amount_payment": "{name} ఎంత కట్టారు? (₹)",
        "reminder": "నమస్తే {name} గారు, {shop} లో మీ బాకీ {amount}. వీలైనప్పుడు చెల్లించండి. ధన్యవాదాలు 🙏",
    },
    "hi": {
        "which": "कौन से {name}?",
        "new": "नया ग्राहक",
        "amount_credit": "{name} ने कितने का उधार लिया? (₹)",
        "amount_payment": "{name} ने कितने रुपये दिए? (₹)",
        "reminder": (
            "नमस्ते {name} जी, {shop} में आपका बकाया {amount} है। "
            "सुविधा अनुसार भुगतान कर दीजिए। धन्यवाद 🙏"
        ),
    },
}


def _t(language: str | None, key: str) -> str:
    return _TEXT.get((language or "en")[:2], _TEXT["en"]).get(key) or _TEXT["en"][key]


class KhataService:
    def __init__(
        self,
        *,
        repository: KhataRepository,
        auth_repository: UserAuthRepository,
        recording_service: RecordingService,
        interpreter: KhataInterpreter,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._repo = repository
        self._auth = auth_repository
        self._recordings = recording_service
        self._interpreter = interpreter
        self._timeout = timeout_seconds

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _language(user: StoredUser) -> str | None:
        return user.dictionary.primary_language if user.dictionary else None

    def _workspace(self, workspace_id: str, user: StoredUser) -> Any:
        ws = self._auth.get_workspace_for_user(workspace_id=workspace_id.strip(), user_id=user.id)
        if ws is None:
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )
        return ws

    def _customer_or_404(self, customer_id: str, workspace_id: str, user: StoredUser) -> Any:
        customer = self._repo.get_customer(customer_id=customer_id.strip(), user_id=user.id)
        if customer is None or customer.workspace_id != workspace_id:
            raise ApplicationError(
                "Customer not found.", error_code="KHATA_CUSTOMER_NOT_FOUND", status_code=404
            )
        return customer

    def _summary_view(self, summary: CustomerSummary) -> dict[str, Any]:
        days_since_payment = None
        reference = summary.last_payment_at or summary.customer.created_at
        if reference:
            days_since_payment = (_now() - datetime.fromisoformat(reference)).days
        overdue = (
            summary.balance_paise > 0
            and days_since_payment is not None
            and days_since_payment >= OVERDUE_DAYS
        )
        return {
            "customer_id": summary.customer.id,
            "name": summary.customer.name,
            "phone": summary.customer.phone,
            "balance_paise": summary.balance_paise,
            "entry_count": summary.entry_count,
            "last_entry_at": summary.last_entry_at,
            "last_payment_at": summary.last_payment_at,
            "days_since_payment": days_since_payment,
            "overdue": overdue,
            "created_at": summary.customer.created_at,
        }

    @staticmethod
    def _entry_view(entry: Entry) -> dict[str, Any]:
        return {
            "entry_id": entry.id,
            "customer_id": entry.customer_id,
            "kind": entry.kind,
            "amount_paise": entry.amount_paise,
            "description": entry.description,
            "source": entry.source,
            "quote": entry.source_quote,
            "run_id": entry.run_id,
            "created_at": entry.created_at,
            "occurred_at": entry.when,
            "items": entry.items,
            "edited": entry.original_amount_paise is not None,
            "original_amount_paise": entry.original_amount_paise,
        }

    def _run_view(
        self, run: KhataRun, summaries: dict[str, CustomerSummary] | None = None
    ) -> dict[str, Any]:
        summaries = summaries or {}
        changes = []
        for change in run.changes:
            if change["type"] == "customer_created":
                continue
            cid = change.get("customer_id")
            summary = summaries.get(cid)
            created = any(
                c["type"] == "customer_created" and c.get("customer_id") == cid for c in run.changes
            )
            changes.append(
                {
                    **{k: v for k, v in change.items() if k not in ("previous_original",)},
                    "customer_name": summary.customer.name if summary else None,
                    "balance_paise": summary.balance_paise if summary else None,
                    "new_customer": created,
                }
            )
        balances = []
        for action in run.actions:
            if isinstance(action, dict) and action.get("_balance_query"):
                cid = action.get("customer_id")
                rows = (
                    [summaries[cid]]
                    if cid in summaries
                    else [s for s in summaries.values() if s.balance_paise > 0]
                )
                balances = [
                    {
                        "customer_id": s.customer.id,
                        "name": s.customer.name,
                        "balance_paise": s.balance_paise,
                    }
                    for s in sorted(rows, key=lambda s: -s.balance_paise)[:20]
                ]
        return {
            "run_id": run.id,
            "status": run.status,
            "transcript": run.transcript,
            "input_kind": run.input_kind,
            "summary": run.summary,
            "questions": run.questions,
            "changes": changes,
            "rejected": run.rejected,
            "balances": balances,
            "created_at": run.created_at,
        }

    def _summaries(self, workspace_id: str, user: StoredUser) -> dict[str, CustomerSummary]:
        return {
            s.customer.id: s
            for s in self._repo.list_customers(workspace_id=workspace_id, user_id=user.id)
        }

    def _localize_questions(
        self, questions: list[dict[str, Any]], language: str | None
    ) -> list[dict[str, Any]]:
        out = []
        for q in questions:
            item = dict(q)
            name = q.get("name") or "?"
            if q["kind"] == "choose_customer":
                item["prompt"] = _t(language, "which").format(name=name)
                item["options"] = [
                    {**o, "label": _t(language, "new")} if o["value"] == "new" else o
                    for o in q["options"]
                ]
            elif q["kind"] == "amount":
                key = "amount_payment" if q.get("entry_kind") == "payment" else "amount_credit"
                item["prompt"] = _t(language, key).format(name=name)
            out.append(item)
        return out

    # ------------------------------------------------------------------ reads

    def book(self, *, user: StoredUser, workspace_id: str) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        summaries = self._repo.list_customers(workspace_id=ws.id, user_id=user.id)
        today = self._repo.entries_since(
            workspace_id=ws.id, user_id=user.id, since_iso=_ist_midnight_utc_iso()
        )
        by_id = {s.customer.id: s for s in summaries}
        runs = self._repo.recent_runs(workspace_id=ws.id, user_id=user.id, limit=30)
        return {
            "workspace_id": ws.id,
            "totals": {
                "outstanding_paise": sum(s.balance_paise for s in summaries if s.balance_paise > 0),
                "advance_paise": -sum(s.balance_paise for s in summaries if s.balance_paise < 0),
                "customers_owing": sum(1 for s in summaries if s.balance_paise > 0),
                "customer_count": len(summaries),
                "today_credit_paise": sum(e.amount_paise for e in today if e.kind == "credit"),
                "today_payment_paise": sum(e.amount_paise for e in today if e.kind == "payment"),
                "overdue_count": sum(1 for s in summaries if self._summary_view(s)["overdue"]),
            },
            "customers": [self._summary_view(s) for s in summaries],
            "recent_runs": [self._run_view(r, by_id) for r in runs],
        }

    def customer(self, *, user: StoredUser, workspace_id: str, customer_id: str) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        customer = self._customer_or_404(customer_id, ws.id, user)
        summary = self._summaries(ws.id, user)[customer.id]
        view = self._summary_view(summary)
        reminder = None
        if summary.balance_paise > 0:
            reminder = _t(self._language(user), "reminder").format(
                name=customer.name, shop=ws.name, amount=format_rupees(summary.balance_paise)
            )
        return {
            "customer": view,
            "entries": [
                self._entry_view(e)
                for e in self._repo.customer_entries(customer_id=customer.id, user_id=user.id)
            ],
            "reminder_text": reminder,
        }

    def day_log(
        self, *, user: StoredUser, workspace_id: str, date_iso: str | None
    ) -> dict[str, Any]:
        """One day's item log across all customers (India time), oldest first."""
        ws = self._workspace(workspace_id, user)
        today = _now().astimezone(IST).date()
        try:
            day = date.fromisoformat(date_iso) if date_iso else today
        except ValueError as exc:
            raise ApplicationError(
                "date must look like 2026-11-29.", error_code="KHATA_INVALID_DATE", status_code=422
            ) from exc
        start = datetime(day.year, day.month, day.day, tzinfo=IST)
        entries = self._repo.entries_between(
            workspace_id=ws.id,
            user_id=user.id,
            start_iso=start.astimezone(UTC).isoformat(),
            end_iso=(start + timedelta(days=1)).astimezone(UTC).isoformat(),
        )
        names = {
            s.customer.id: s.customer.name
            for s in self._repo.list_customers(workspace_id=ws.id, user_id=user.id)
        }
        # Items given on credit that day, added up per product and unit ("బియ్యం 7 kg").
        totals: dict[tuple[str, str | None], dict[str, Any]] = {}
        for entry in entries:
            for item in entry.items:
                key = (item["name"].casefold(), item.get("unit"))
                bucket = totals.setdefault(
                    key,
                    {
                        "name": item["name"],
                        "unit": item.get("unit"),
                        "quantity": 0.0,
                        "count": 0,
                        "numeric": True,
                        "price_paise": 0,
                    },
                )
                bucket["count"] += 1
                bucket["price_paise"] += item.get("price_paise") or 0
                try:
                    bucket["quantity"] += float(item.get("quantity") or 0)
                except ValueError:
                    bucket["numeric"] = False
        item_totals = [
            {
                "name": b["name"],
                "unit": b["unit"],
                "quantity": (
                    (
                        str(int(b["quantity"]))
                        if float(b["quantity"]).is_integer()
                        else str(round(b["quantity"], 3))
                    )
                    if b["numeric"] and b["quantity"]
                    else None
                ),
                "times": b["count"],
                "price_paise": b["price_paise"] or None,
            }
            for b in sorted(totals.values(), key=lambda b: -b["count"])
        ]
        since = datetime(today.year, today.month, today.day, tzinfo=IST) - timedelta(days=13)
        per_day: dict[str, int] = {}
        for moment in self._repo.daily_counts(
            workspace_id=ws.id, user_id=user.id, since_iso=since.astimezone(UTC).isoformat()
        ):
            key = datetime.fromisoformat(moment).astimezone(IST).date().isoformat()
            per_day[key] = per_day.get(key, 0) + 1
        return {
            "date": day.isoformat(),
            "is_today": day == today,
            "entries": [
                {**self._entry_view(e), "customer_name": names.get(e.customer_id, "?")}
                for e in entries
            ],
            "totals": {
                "credit_paise": sum(e.amount_paise for e in entries if e.kind == "credit"),
                "payment_paise": sum(e.amount_paise for e in entries if e.kind == "payment"),
                "entry_count": len(entries),
                "customer_count": len({e.customer_id for e in entries}),
            },
            "item_totals": item_totals,
            "days": [
                {
                    "date": (today - timedelta(days=i)).isoformat(),
                    "count": per_day.get((today - timedelta(days=i)).isoformat(), 0),
                }
                for i in range(14)
            ],
        }

    # ------------------------------------------------------------------ voice

    def _resolve_input(
        self,
        workspace_id: str,
        user: StoredUser,
        *,
        recording_id: str | None,
        attempt_id: str | None,
        text: str | None,
    ) -> tuple[str, str, str | None]:
        if text is not None and text.strip():
            cleaned = text.strip()
            if len(cleaned) > MAX_TEXT_INPUT:
                raise ApplicationError(
                    "That is too long.", error_code="KHATA_TEXT_TOO_LONG", status_code=422
                )
            return cleaned, "text", None
        if not recording_id:
            raise ApplicationError(
                "Send a recording or text.", error_code="KHATA_INPUT_MISSING", status_code=422
            )
        detail = self._recordings.get_recording_detail(
            recording_id=recording_id.strip(), user_id=user.id
        )
        if detail.detail.recording.workspace_id != workspace_id:
            raise RecordingNotFoundError()
        attempt = select_succeeded_attempt(detail.detail, requested_attempt_id=attempt_id)
        transcript = (attempt.transcript or "").strip()
        if not transcript:
            raise ApplicationError(
                "Nothing was heard in this recording.",
                error_code="EMPTY_TRANSCRIPT",
                status_code=422,
            )
        return transcript, "voice", detail.detail.recording.id

    async def speak(
        self,
        *,
        user: StoredUser,
        workspace_id: str,
        idempotency_key: str,
        recording_id: str | None = None,
        transcription_attempt_id: str | None = None,
        text: str | None = None,
    ) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        key = idempotency_key.strip()
        if not key or len(key) > 128:
            raise ApplicationError(
                "idempotency_key must be 1-128 characters.",
                error_code="INVALID_IDEMPOTENCY_KEY",
                status_code=422,
            )
        replay = self._repo.find_run(workspace_id=ws.id, user_id=user.id, idempotency_key=key)
        if replay is not None:
            return {
                "run": self._run_view(replay, self._summaries(ws.id, user)),
                "book": self.book(user=user, workspace_id=ws.id),
            }

        transcript, input_kind, rec_id = self._resolve_input(
            ws.id, user, recording_id=recording_id, attempt_id=transcription_attempt_id, text=text
        )
        if not self._interpreter.is_configured:
            raise KhataIntelligenceUnavailableError()
        language = self._language(user)
        summaries = self._repo.list_customers(workspace_id=ws.id, user_id=user.id)
        recent = self._repo.recent_entries(
            workspace_id=ws.id, user_id=user.id, limit=CONTEXT_ENTRIES
        )
        names = {s.customer.id: s.customer.name for s in summaries}
        now = _now()
        run = KhataRun(
            id=f"krun_{uuid4().hex[:20]}",
            workspace_id=ws.id,
            user_id=user.id,
            idempotency_key=key,
            input_kind=input_kind,
            recording_id=rec_id,
            transcript=transcript,
            status="failed",
            summary="",
            created_at=_iso(now),
            updated_at=_iso(now),
        )
        request = KhataInterpretRequest(
            transcript=transcript,
            language=language,
            today_iso=now.astimezone(IST).strftime("%Y-%m-%dT%H:%M (%A)"),
            customers=_customer_context(summaries[:CONTEXT_CUSTOMERS]),
            recent_entries=[
                {
                    "entry_id": e.id,
                    "customer_id": e.customer_id,
                    "customer_name": names.get(e.customer_id),
                    "kind": e.kind,
                    "amount_rupees": e.amount_paise / 100,
                    "description": e.description,
                    "when": datetime.fromisoformat(e.when).astimezone(IST).strftime("%d %b %H:%M"),
                }
                for e in recent
            ],
        )
        try:
            proposal = await asyncio.wait_for(
                self._interpreter.interpret(request), timeout=self._timeout
            )
        except (TimeoutError, ScalarBaseError) as exc:
            run.summary = str(getattr(exc, "message", "Understanding took too long."))[:300]
            self._repo.save_run(run)
            if isinstance(exc, ScalarBaseError):
                raise
            raise RequestTimeoutError(
                "Understanding the voice took too long.", error_code="KHATA_TIMEOUT"
            ) from exc

        run.summary = proposal.summary
        # Keep the AI's raw operations so answered questions can be re-planned exactly.
        run.actions = list(proposal.operations)
        return self._plan_and_apply(
            run, user, ws, summaries, recent, resolutions={}, ai_questions=proposal.questions
        )

    def _plan_and_apply(
        self,
        run: KhataRun,
        user: StoredUser,
        ws: Any,
        summaries: list[CustomerSummary],
        recent: list[Entry],
        *,
        resolutions: dict[int, dict[str, Any]],
        ai_questions: list[str] | None = None,
    ) -> dict[str, Any]:
        language = self._language(user)
        raw_ops = [a for a in run.actions if isinstance(a, dict) and not a.get("_balance_query")]
        plan = plan_operations(
            raw_ops,
            transcript=run.transcript,
            customers=summaries,
            recent_entries=recent,
            resolutions=resolutions,
            now=_now(),
        )
        run.rejected = plan.rejected
        run.updated_at = _iso()
        balance_queries = [a for a in plan.actions if a["type"] == "ask_balance"]
        writes = [a for a in plan.actions if a["type"] != "ask_balance"]
        run.actions = raw_ops + [
            {"_balance_query": True, "customer_id": q.get("customer_id")} for q in balance_queries
        ]

        if plan.questions:
            run.status = "awaiting"
            run.questions = self._localize_questions(plan.questions, language)
            self._repo.save_run(run)
        elif writes:
            run.changes = self._repo.apply_actions(
                workspace_id=ws.id,
                user_id=user.id,
                run_id=run.id,
                source="voice",
                actions=writes,
                now_iso=_iso(),
            )
            run.questions = []
            run.status = "applied" if run.changes else "no_op"
            self._repo.save_run(run)
        else:
            run.status = "answered" if balance_queries else "no_op"
            run.questions = [
                {"id": f"ai{i}", "kind": "speak", "prompt": q, "options": []}
                for i, q in enumerate(ai_questions or [])
            ]
            self._repo.save_run(run)
        fresh = self._summaries(ws.id, user)
        return {"run": self._run_view(run, fresh), "book": self.book(user=user, workspace_id=ws.id)}

    def answer(
        self, *, user: StoredUser, workspace_id: str, run_id: str, answers: list[dict[str, Any]]
    ) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        run = self._repo.get_run(run_id=run_id.strip(), user_id=user.id)
        if run is None or run.workspace_id != ws.id:
            raise ApplicationError(
                "Voice entry not found.", error_code="KHATA_RUN_NOT_FOUND", status_code=404
            )
        if run.status != "awaiting":
            raise ConflictError("This was already answered.", error_code="KHATA_RUN_NOT_AWAITING")
        given = {str(a.get("question_id")): a.get("value") for a in answers}
        resolutions: dict[int, dict[str, Any]] = {}
        for q in run.questions:
            value = given.get(q["id"])
            if value in (None, ""):
                raise ApplicationError(
                    "Please answer every question.",
                    error_code="KHATA_ANSWER_MISSING",
                    status_code=422,
                )
            slot = resolutions.setdefault(int(q["op_index"]), {})
            if q["kind"] == "choose_customer":
                if value not in {o["value"] for o in q["options"]}:
                    raise ApplicationError(
                        "Pick one of the choices.",
                        error_code="KHATA_ANSWER_INVALID",
                        status_code=422,
                    )
                slot["customer"] = value
            elif q["kind"] == "amount":
                paise = parse_amount_paise(value)
                if paise is None:
                    raise ApplicationError(
                        "Enter an amount in rupees (₹1 to ₹10,00,000).",
                        error_code="KHATA_ANSWER_INVALID",
                        status_code=422,
                    )
                slot["amount"] = paise
        summaries = self._repo.list_customers(workspace_id=ws.id, user_id=user.id)
        recent = self._repo.recent_entries(
            workspace_id=ws.id, user_id=user.id, limit=CONTEXT_ENTRIES
        )
        return self._plan_and_apply(run, user, ws, summaries, recent, resolutions=resolutions)

    def undo(self, *, user: StoredUser, workspace_id: str, run_id: str) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        run = self._repo.get_run(run_id=run_id.strip(), user_id=user.id)
        if run is None or run.workspace_id != ws.id:
            raise ApplicationError(
                "Voice entry not found.", error_code="KHATA_RUN_NOT_FOUND", status_code=404
            )
        if run.status != "applied":
            raise ConflictError(
                "There is nothing to undo here.", error_code="KHATA_NOTHING_TO_UNDO"
            )
        self._repo.undo_changes(user_id=user.id, changes=run.changes, now_iso=_iso())
        run.status = "undone"
        run.updated_at = _iso()
        self._repo.save_run(run)
        return {
            "run": self._run_view(run, self._summaries(ws.id, user)),
            "book": self.book(user=user, workspace_id=ws.id),
        }

    # ------------------------------------------------------------------ manual edits

    def add_entry(
        self,
        *,
        user: StoredUser,
        workspace_id: str,
        kind: str,
        amount: Any,
        customer_id: str | None = None,
        customer_name: str | None = None,
        description: str | None = None,
        items: list[dict[str, Any]] | None = None,
        taken_at: str | None = None,
    ) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        if kind not in ENTRY_KINDS:
            raise ApplicationError(
                "kind must be credit or payment.", error_code="KHATA_INVALID_KIND", status_code=422
            )
        paise = parse_amount_paise(amount)
        if paise is None:
            raise ApplicationError(
                "Enter an amount in rupees (₹1 to ₹10,00,000).",
                error_code="KHATA_INVALID_AMOUNT",
                status_code=422,
            )
        cleaned_items = clean_items(items) if kind == "credit" else []
        if customer_id:
            self._customer_or_404(customer_id, ws.id, user)
        elif not (customer_name or "").strip():
            raise ApplicationError(
                "Choose or name a customer.", error_code="KHATA_CUSTOMER_REQUIRED", status_code=422
            )
        changes = self._repo.apply_actions(
            workspace_id=ws.id,
            user_id=user.id,
            run_id=None,
            source="manual",
            actions=[
                {
                    "type": "add_entry",
                    "kind": kind,
                    "amount_paise": paise,
                    "description": (description or "").strip()[:200] or items_text(cleaned_items),
                    "items": cleaned_items,
                    "occurred_at": parse_spoken_time(taken_at, now=_now()) if taken_at else None,
                    "customer_id": customer_id,
                    "new_customer_name": None
                    if customer_id
                    else (customer_name or "").strip()[:80],
                }
            ],
            now_iso=_iso(),
        )
        cid = next(c["customer_id"] for c in changes if c["type"] == "entry_added")
        return self.customer(user=user, workspace_id=ws.id, customer_id=cid)

    def update_entry(
        self, *, user: StoredUser, workspace_id: str, entry_id: str, amount: Any
    ) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        entry = self._repo.get_entry(entry_id=entry_id.strip(), user_id=user.id)
        if entry is None or entry.workspace_id != ws.id or entry.deleted_at:
            raise ApplicationError(
                "Entry not found.", error_code="KHATA_ENTRY_NOT_FOUND", status_code=404
            )
        paise = parse_amount_paise(amount)
        if paise is None:
            raise ApplicationError(
                "Enter an amount in rupees (₹1 to ₹10,00,000).",
                error_code="KHATA_INVALID_AMOUNT",
                status_code=422,
            )
        self._repo.apply_actions(
            workspace_id=ws.id,
            user_id=user.id,
            run_id=None,
            source="manual",
            actions=[{"type": "correct_entry", "entry_id": entry.id, "amount_paise": paise}],
            now_iso=_iso(),
        )
        return self.customer(user=user, workspace_id=ws.id, customer_id=entry.customer_id)

    def delete_entry(self, *, user: StoredUser, workspace_id: str, entry_id: str) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        entry = self._repo.get_entry(entry_id=entry_id.strip(), user_id=user.id)
        if entry is None or entry.workspace_id != ws.id or entry.deleted_at:
            raise ApplicationError(
                "Entry not found.", error_code="KHATA_ENTRY_NOT_FOUND", status_code=404
            )
        self._repo.apply_actions(
            workspace_id=ws.id,
            user_id=user.id,
            run_id=None,
            source="manual",
            actions=[{"type": "remove_entry", "entry_id": entry.id}],
            now_iso=_iso(),
        )
        return self.customer(user=user, workspace_id=ws.id, customer_id=entry.customer_id)

    def update_customer(
        self,
        *,
        user: StoredUser,
        workspace_id: str,
        customer_id: str,
        name: str | None,
        phone: str | None,
    ) -> dict[str, Any]:
        ws = self._workspace(workspace_id, user)
        customer = self._customer_or_404(customer_id, ws.id, user)
        cleaned_name = name.strip()[:80] if name is not None else None
        if cleaned_name == "":
            raise ApplicationError(
                "Name cannot be empty.", error_code="KHATA_NAME_REQUIRED", status_code=422
            )
        cleaned_phone: str | None = None
        if phone is not None:
            if phone.strip() == "":
                cleaned_phone = ""
            else:
                cleaned_phone = clean_phone(phone)
                if cleaned_phone is None:
                    raise ApplicationError(
                        "Enter a 10-digit mobile number.",
                        error_code="KHATA_INVALID_PHONE",
                        status_code=422,
                    )
        self._repo.update_customer(
            customer_id=customer.id,
            user_id=user.id,
            name=cleaned_name,
            phone=cleaned_phone,
            now_iso=_iso(),
        )
        return self.customer(user=user, workspace_id=ws.id, customer_id=customer.id)

    def delete_customer(self, *, user: StoredUser, workspace_id: str, customer_id: str) -> None:
        ws = self._workspace(workspace_id, user)
        customer = self._customer_or_404(customer_id, ws.id, user)
        self._repo.delete_customer(customer_id=customer.id, user_id=user.id)

    # ------------------------------------------------------------------ acknowledgement links

    def share_link(
        self, *, user: StoredUser, workspace_id: str, customer_id: str, create: bool
    ) -> dict[str, Any] | None:
        ws = self._workspace(workspace_id, user)
        customer = self._customer_or_404(customer_id, ws.id, user)
        row = self._repo.active_link(customer_id=customer.id, user_id=user.id)
        if row is None and create:
            row = self._repo.create_link(
                token=secrets.token_urlsafe(24),  # 192 random bits: cannot be guessed
                customer_id=customer.id,
                workspace_id=ws.id,
                user_id=user.id,
                now_iso=_iso(),
            )
        return _link_view(row) if row else None

    def revoke_share_link(self, *, user: StoredUser, workspace_id: str, customer_id: str) -> None:
        ws = self._workspace(workspace_id, user)
        customer = self._customer_or_404(customer_id, ws.id, user)
        self._repo.revoke_links(customer_id=customer.id, user_id=user.id, now_iso=_iso())

    def public_statement(self, *, token: str) -> dict[str, Any]:
        """What the customer sees: only their own account, no internal ids, phone masked."""
        cleaned = (token or "").strip()
        if not _TOKEN_SHAPE.match(cleaned):
            raise KhataLinkNotFoundError()
        link = self._repo.resolve_link(token=cleaned)
        if link is None:
            raise KhataLinkNotFoundError()
        customer = self._repo.get_customer(customer_id=link["customer_id"], user_id=link["user_id"])
        workspace = self._auth.get_workspace_for_user(
            workspace_id=link["workspace_id"], user_id=link["user_id"]
        )
        owner = self._auth.get_user_by_id(link["user_id"])
        if customer is None or workspace is None:
            raise KhataLinkNotFoundError()
        entries = self._repo.customer_entries(customer_id=customer.id, user_id=link["user_id"])
        balance = sum(e.amount_paise if e.kind == "credit" else -e.amount_paise for e in entries)
        self._repo.record_link_view(token=cleaned, now_iso=_iso())
        return {
            "shop_name": workspace.name,
            "language": owner.dictionary.primary_language if owner and owner.dictionary else None,
            "customer": {
                "name": customer.name,
                "phone": _mask_phone(customer.phone),
                "balance_paise": balance,
            },
            "entries": [
                {
                    "entry_id": f"e{index}",
                    "kind": e.kind,
                    "amount_paise": e.amount_paise,
                    "items": e.items,
                    "description": e.description,
                    "occurred_at": e.when,
                    "edited": e.original_amount_paise is not None,
                }
                for index, e in enumerate(entries)
            ],
            "generated_at": _iso(),
        }
