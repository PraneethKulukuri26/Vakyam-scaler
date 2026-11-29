"""Pin lists and forms so they stay at the top of the workspace, above the day-by-day timeline."""

from datetime import UTC, datetime

from voice_engine.application.auth.dto import StoredUser
from voice_engine.application.auth.ports import UserAuthRepository
from voice_engine.application.pins.ports import PIN_ITEM_TYPES, PinRepository, WorkspacePin
from voice_engine.core.errors import ApplicationError

MAX_PINS_PER_WORKSPACE = 10


class PinService:
    def __init__(self, *, repository: PinRepository, auth_repository: UserAuthRepository) -> None:
        self._repo = repository
        self._auth = auth_repository

    def _require_workspace(self, workspace_id: str, user: StoredUser) -> str:
        cleaned = workspace_id.strip()
        if self._auth.get_workspace_for_user(workspace_id=cleaned, user_id=user.id) is None:
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )
        return cleaned

    @staticmethod
    def _check_type(item_type: str) -> str:
        cleaned = item_type.strip().lower()
        if cleaned not in PIN_ITEM_TYPES:
            raise ApplicationError(
                "Only lists and forms can be pinned.",
                error_code="PIN_INVALID_TYPE",
                status_code=400,
            )
        return cleaned

    def list_pins(self, *, user: StoredUser, workspace_id: str) -> list[WorkspacePin]:
        ws = self._require_workspace(workspace_id, user)
        return self._repo.list_pins(workspace_id=ws, user_id=user.id)

    def pin(
        self, *, user: StoredUser, workspace_id: str, item_type: str, item_id: str
    ) -> WorkspacePin:
        ws = self._require_workspace(workspace_id, user)
        kind = self._check_type(item_type)
        item = item_id.strip()
        if not self._repo.item_exists(
            workspace_id=ws, user_id=user.id, item_type=kind, item_id=item
        ):
            raise ApplicationError(
                "That item is not in this workspace.",
                error_code="PIN_ITEM_NOT_FOUND",
                status_code=404,
            )
        existing = self._repo.list_pins(workspace_id=ws, user_id=user.id)
        for pin in existing:
            if pin.item_type == kind and pin.item_id == item:
                return pin  # pinning twice is harmless
        if len(existing) >= MAX_PINS_PER_WORKSPACE:
            raise ApplicationError(
                f"You can pin up to {MAX_PINS_PER_WORKSPACE} items. Unpin one first.",
                error_code="PIN_LIMIT_REACHED",
                status_code=400,
            )
        return self._repo.pin(
            workspace_id=ws,
            user_id=user.id,
            item_type=kind,
            item_id=item,
            pinned_at=datetime.now(UTC).isoformat(),
        )

    def unpin(self, *, user: StoredUser, workspace_id: str, item_type: str, item_id: str) -> None:
        ws = self._require_workspace(workspace_id, user)
        self._repo.unpin(
            workspace_id=ws,
            user_id=user.id,
            item_type=self._check_type(item_type),
            item_id=item_id.strip(),
        )
