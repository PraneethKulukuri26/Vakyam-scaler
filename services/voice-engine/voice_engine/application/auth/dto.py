"""Pure Python DTOs for user authentication, profile dictionaries, and history records."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class VoiceProfileDictionaryDTO:
    """Structured onboarding preference dictionary stored per user."""

    primary_language: str
    secondary_languages: list[str]
    speaking_style: str
    work_domain: str
    preferred_output_goal: str
    speaking_environments: list[str]
    frequent_terms: list[str]
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize dictionary fields cleanly."""
        return {
            "primary_language": self.primary_language,
            "secondary_languages": self.secondary_languages,
            "speaking_style": self.speaking_style,
            "work_domain": self.work_domain,
            "preferred_output_goal": self.preferred_output_goal,
            "speaking_environments": self.speaking_environments,
            "frequent_terms": self.frequent_terms,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class StoredUser:
    """User account entity returned by persistence ports (never includes password hash)."""

    id: str
    identifier: str
    display_name: str
    onboarding_completed: bool
    created_at: str
    updated_at: str
    dictionary: VoiceProfileDictionaryDTO | None = None


@dataclass(frozen=True)
class StoredSession:
    """Authenticated user session record."""

    id: str
    user_id: str
    expires_at: str
    revoked_at: str | None


@dataclass(frozen=True)
class StoredVoiceRecord:
    """Persisted user voice record metadata."""

    id: str
    user_id: str
    title: str
    language: str
    transcript: str
    duration_ms: int | None
    created_at: str


@dataclass(frozen=True)
class StoredWorkspace:
    """Persisted user workspace entity owned strictly by `user_id`."""

    id: str
    user_id: str
    name: str
    purpose: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class IdentifyAccountResult:
    """Result of checking whether an email/phone identifier already exists."""

    normalized_identifier: str
    registered: bool


@dataclass(frozen=True)
class AuthSessionResult:
    """Result of successful registration or password login."""

    user: StoredUser
    access_token: str
    expires_at: str
