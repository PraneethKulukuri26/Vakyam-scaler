"""Pure domain entities and Decimal-safe normalization helpers for Lists."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from voice_engine.domain.lists.exceptions import ListDomainError

_SPACE_RE = re.compile(r"\s+")
_MAX_TITLE_LEN = 120
_MAX_DESC_LEN = 500
_MAX_CAT_LEN = 80
_MAX_ITEM_NAME_LEN = 160
_MAX_UNIT_LEN = 40


class ListStatus(StrEnum):
    """Lifecycle status for a persisted workspace list."""

    ACTIVE = "active"
    ARCHIVED = "archived"


class ListActorType(StrEnum):
    """Source actor responsible for producing a list revision."""

    USER = "user"
    VOICE = "voice"
    RESTORE = "restore"


def normalize_name(raw: str, *, field_label: str = "Name", max_length: int = 160) -> str:
    """Trim and collapse internal whitespace, enforcing non-empty and max-length bounds."""
    cleaned = _SPACE_RE.sub(" ", raw).strip()
    if not cleaned:
        raise ListDomainError(f"{field_label} cannot be empty.")
    if len(cleaned) > max_length:
        raise ListDomainError(f"{field_label} must not exceed {max_length} characters.")
    return cleaned


def casefold_key(raw: str) -> str:
    """Return case-insensitive comparison key preserving Unicode characters safely."""
    return _SPACE_RE.sub(" ", raw).strip().casefold()


def parse_decimal_quantity(
    value: Decimal | int | str | None,
) -> Decimal | None:
    """Parse an exact decimal quantity, rejecting floats/booleans/negative values."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ListDomainError("Quantity must be a numeric value, not a boolean.")
    if isinstance(value, float):
        raise ListDomainError(
            "Quantity must use an exact decimal string or integer rather than binary float."
        )

    raw_str = str(value).strip()
    if not raw_str:
        return None

    try:
        dec = Decimal(raw_str)
    except InvalidOperation as exc:
        raise ListDomainError(f"Invalid quantity value '{value}'.") from exc

    if not dec.is_finite():
        raise ListDomainError("Quantity must be a finite decimal number.")
    if dec <= Decimal("0"):
        raise ListDomainError("Quantity must be greater than zero.")

    normalized = dec.normalize()
    if normalized == normalized.to_integral_value():
        return Decimal(int(normalized))
    return normalized


def format_decimal_quantity(value: Decimal | None) -> str | None:
    """Format Decimal cleanly without scientific notation or redundant trailing zeroes."""
    if value is None:
        return None
    normalized = value.normalize()
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def normalize_unit(raw: str | None) -> str | None:
    """Validate optional item unit string."""
    if raw is None:
        return None
    cleaned = _SPACE_RE.sub(" ", raw).strip()
    if not cleaned:
        return None
    if len(cleaned) > _MAX_UNIT_LEN:
        raise ListDomainError(f"Unit must not exceed {_MAX_UNIT_LEN} characters.")
    return cleaned


def normalize_description(raw: str | None) -> str | None:
    """Validate optional description text."""
    if raw is None:
        return None
    cleaned = _SPACE_RE.sub(" ", raw).strip()
    if not cleaned:
        return None
    if len(cleaned) > _MAX_DESC_LEN:
        raise ListDomainError(f"Description must not exceed {_MAX_DESC_LEN} characters.")
    return cleaned


@dataclass(frozen=True)
class ListItem:
    """Single item belonging to a ListCategory, preserving original and normalized names."""

    id: str
    list_id: str
    category_id: str
    name: str
    original_name: str
    normalized_name: str
    description: str | None
    quantity: Decimal | None
    unit: str | None
    checked: bool
    sort_order: int
    created_at: str
    updated_at: str

    def __post_init__(self) -> None:
        if len(self.name) > _MAX_ITEM_NAME_LEN or not self.name.strip():
            raise ListDomainError("List item display name is invalid.")
        if len(self.original_name) > _MAX_ITEM_NAME_LEN or not self.original_name.strip():
            raise ListDomainError("List item original_name is invalid.")


@dataclass(frozen=True)
class ListCategory:
    """Dynamic category grouping related items within a WorkspaceList."""

    id: str
    list_id: str
    name: str
    normalized_name: str
    sort_order: int
    items: tuple[ListItem, ...]
    created_at: str
    updated_at: str

    def __post_init__(self) -> None:
        if len(self.name) > _MAX_CAT_LEN or not self.name.strip():
            raise ListDomainError("Category name is invalid.")


@dataclass(frozen=True)
class WorkspaceList:
    """Canonical first-class List artifact scoped to a Workspace."""

    id: str
    workspace_id: str
    user_id: str
    title: str
    title_is_manual: bool
    description: str | None
    status: ListStatus
    current_revision: int
    categories: tuple[ListCategory, ...]
    created_at: str
    updated_at: str

    def __post_init__(self) -> None:
        if len(self.title) > _MAX_TITLE_LEN or not self.title.strip():
            raise ListDomainError("List title is invalid.")
        if self.current_revision < 1:
            raise ListDomainError("List revision must be >= 1.")


@dataclass(frozen=True)
class ListArtifactState:
    """Typed read-only snapshot of an existing list passed into Layer 2 Use-Case handlers."""

    list_id: str
    workspace_id: str
    title: str
    title_is_manual: bool
    description: str | None
    current_revision: int
    categories: tuple[ListCategory, ...]

    @classmethod
    def from_workspace_list(cls, workspace_list: WorkspaceList) -> "ListArtifactState":
        """Build typed read-only artifact state from canonical WorkspaceList."""
        return cls(
            list_id=workspace_list.id,
            workspace_id=workspace_list.workspace_id,
            title=workspace_list.title,
            title_is_manual=workspace_list.title_is_manual,
            description=workspace_list.description,
            current_revision=workspace_list.current_revision,
            categories=workspace_list.categories,
        )


@dataclass(frozen=True)
class ListRevision:
    """Immutable revision record preserving historical state and applied operations."""

    id: str
    list_id: str
    revision_number: int
    actor_type: ListActorType
    actor_id: str
    summary: str
    operations_json: str
    snapshot: WorkspaceList
    created_at: str
