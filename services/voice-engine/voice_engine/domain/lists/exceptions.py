"""Pure domain exceptions for workspace list artifacts, concurrency, and validation."""

from typing import Any

from voice_engine.core.errors import ApplicationError, ConflictError


class ListDomainError(ApplicationError):
    """Raised when list entities or operations violate domain validation rules."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "LIST_VALIDATION_ERROR",
        status_code: int = 422,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=status_code,
            details=details,
        )


class ListNotFoundError(ApplicationError):
    """Raised when a list does not exist or is not accessible to the workspace owner."""

    def __init__(
        self,
        message: str = "List not found or you do not have access to it.",
    ) -> None:
        super().__init__(message, error_code="LIST_NOT_FOUND", status_code=404)


class ListCategoryNotFoundError(ApplicationError):
    """Raised when a target list category does not exist on the list."""

    def __init__(self, message: str = "List category not found.") -> None:
        super().__init__(message, error_code="LIST_CATEGORY_NOT_FOUND", status_code=404)


class ListItemNotFoundError(ApplicationError):
    """Raised when a target list item does not exist on the list."""

    def __init__(self, message: str = "List item not found.") -> None:
        super().__init__(message, error_code="LIST_ITEM_NOT_FOUND", status_code=404)


class ListRevisionNotFoundError(ApplicationError):
    """Raised when a requested historical list revision does not exist."""

    def __init__(self, message: str = "List revision not found.") -> None:
        super().__init__(message, error_code="LIST_REVISION_NOT_FOUND", status_code=404)


class RevisionConflictError(ConflictError):
    """Raised when optimistic concurrency detects a stale expected revision."""

    def __init__(
        self,
        *,
        expected_revision: int,
        actual_revision: int,
    ) -> None:
        super().__init__(
            f"List was modified concurrently (expected revision {expected_revision}, "
            f"current revision is {actual_revision}). Please refresh and try again.",
            error_code="REVISION_CONFLICT",
        )
        self.details = {
            "expected_revision": expected_revision,
            "actual_revision": actual_revision,
        }


class DuplicateCategoryError(ConflictError):
    """Raised when creating or renaming a category to a name already present on the list."""

    def __init__(self, category_name: str) -> None:
        super().__init__(
            f"Category '{category_name}' already exists in this list.",
            error_code="DUPLICATE_CATEGORY",
        )
