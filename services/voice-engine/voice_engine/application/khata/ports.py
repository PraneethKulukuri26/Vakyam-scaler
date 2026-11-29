"""Ports for the voice credit book."""

from dataclasses import dataclass, field
from typing import Any, Protocol

from voice_engine.domain.khata.model import Customer, CustomerSummary, Entry, KhataRun


class KhataRepository(Protocol):
    def list_customers(self, *, workspace_id: str, user_id: str) -> list[CustomerSummary]: ...

    def get_customer(self, *, customer_id: str, user_id: str) -> Customer | None: ...

    def customer_entries(self, *, customer_id: str, user_id: str) -> list[Entry]: ...

    def recent_entries(self, *, workspace_id: str, user_id: str, limit: int) -> list[Entry]: ...

    def entries_since(self, *, workspace_id: str, user_id: str, since_iso: str) -> list[Entry]: ...

    def entries_between(
        self, *, workspace_id: str, user_id: str, start_iso: str, end_iso: str
    ) -> list[Entry]: ...

    def daily_counts(self, *, workspace_id: str, user_id: str, since_iso: str) -> list[str]: ...

    def get_entry(self, *, entry_id: str, user_id: str) -> Entry | None: ...

    def apply_actions(
        self,
        *,
        workspace_id: str,
        user_id: str,
        run_id: str | None,
        source: str,
        actions: list[dict[str, Any]],
        now_iso: str,
    ) -> list[dict[str, Any]]:
        """Apply add/correct/remove/phone actions in one transaction; return a change log."""
        ...

    def undo_changes(
        self, *, user_id: str, changes: list[dict[str, Any]], now_iso: str
    ) -> None: ...

    def update_customer(
        self, *, customer_id: str, user_id: str, name: str | None, phone: str | None, now_iso: str
    ) -> Customer: ...

    def delete_customer(self, *, customer_id: str, user_id: str) -> None: ...

    def active_link(self, *, customer_id: str, user_id: str) -> dict[str, Any] | None: ...

    def create_link(
        self, *, token: str, customer_id: str, workspace_id: str, user_id: str, now_iso: str
    ) -> dict[str, Any]: ...

    def revoke_links(self, *, customer_id: str, user_id: str, now_iso: str) -> None: ...

    def resolve_link(self, *, token: str) -> dict[str, Any] | None: ...

    def record_link_view(self, *, token: str, now_iso: str) -> None: ...

    def save_run(self, run: KhataRun) -> KhataRun: ...

    def get_run(self, *, run_id: str, user_id: str) -> KhataRun | None: ...

    def find_run(
        self, *, workspace_id: str, user_id: str, idempotency_key: str
    ) -> KhataRun | None: ...

    def recent_runs(self, *, workspace_id: str, user_id: str, limit: int) -> list[KhataRun]: ...


@dataclass(frozen=True)
class KhataInterpretRequest:
    transcript: str
    language: str | None
    today_iso: str
    customers: list[dict[str, Any]]
    recent_entries: list[dict[str, Any]]


@dataclass(frozen=True)
class KhataProposal:
    outcome: str  # "apply" | "clarify" | "no_op"
    summary: str
    operations: list[dict[str, Any]] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    llm_model: str | None = None
    llm_latency_ms: int | None = None


class KhataInterpreter(Protocol):
    @property
    def is_configured(self) -> bool: ...

    async def interpret(self, request: KhataInterpretRequest) -> KhataProposal: ...
