"""Ports for workspace pins."""

from dataclasses import dataclass
from typing import Protocol

PIN_ITEM_TYPES = ("list", "form")


@dataclass(frozen=True)
class WorkspacePin:
    item_type: str  # "list" | "form"
    item_id: str
    pinned_at: str


class PinRepository(Protocol):
    def list_pins(self, *, workspace_id: str, user_id: str) -> list[WorkspacePin]: ...

    def item_exists(
        self, *, workspace_id: str, user_id: str, item_type: str, item_id: str
    ) -> bool: ...

    def pin(
        self, *, workspace_id: str, user_id: str, item_type: str, item_id: str, pinned_at: str
    ) -> WorkspacePin: ...

    def unpin(self, *, workspace_id: str, user_id: str, item_type: str, item_id: str) -> None: ...
