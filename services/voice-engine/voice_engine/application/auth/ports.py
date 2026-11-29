"""Persistence port for user accounts, sessions, voice profile dictionaries, and records."""

from typing import Any, Protocol

from voice_engine.application.auth.dto import (
    StoredSession,
    StoredUser,
    StoredVoiceRecord,
    StoredWorkspace,
)


class UserAuthRepository(Protocol):
    """Abstract storage contract decouples AuthService from SQLite implementation details."""

    def initialize(self) -> None:
        """Create required tables and indexes if absent."""
        ...

    def get_user_by_identifier(self, identifier: str) -> tuple[StoredUser, str] | None:
        """Return (StoredUser, password_hash) matching normalized email or phone."""
        ...

    def get_user_by_id(self, user_id: str) -> StoredUser | None:
        """Return user and optional profile dictionary by ID."""
        ...

    def create_user(
        self,
        *,
        user_id: str,
        identifier: str,
        display_name: str,
        password_hash: str,
        created_at: str,
    ) -> StoredUser:
        """Persist a newly registered user account."""
        ...

    def create_session(
        self,
        *,
        session_id: str,
        user_id: str,
        token_hash: str,
        expires_at: str,
        created_at: str,
    ) -> StoredSession:
        """Persist a hashed session token with expiration timestamp."""
        ...

    def get_session_and_user(self, token_hash: str) -> tuple[StoredSession, StoredUser] | None:
        """Look up session and owning user by SHA-256 token hash."""
        ...

    def revoke_session(self, token_hash: str, *, revoked_at: str) -> None:
        """Mark a session revoked by token hash."""
        ...

    def upsert_profile_dictionary(
        self,
        *,
        user_id: str,
        display_name: str,
        dictionary: dict[str, Any],
    ) -> StoredUser:
        """Save user's generalized onboarding profile dictionary and mark onboarding complete."""
        ...

    def list_user_records(self, user_id: str) -> list[StoredVoiceRecord]:
        """Return persisted voice records belonging strictly to `user_id`."""
        ...

    def list_user_workspaces(self, user_id: str) -> list[StoredWorkspace]:
        """Return persisted workspaces owned strictly by `user_id`."""
        ...

    def create_workspace(
        self,
        *,
        workspace_id: str,
        user_id: str,
        name: str,
        name_normalized: str,
        purpose: str | None,
        created_at: str,
    ) -> StoredWorkspace:
        """Persist a new workspace owned by `user_id`."""
        ...

    def get_workspace_for_user(
        self,
        *,
        workspace_id: str,
        user_id: str,
    ) -> StoredWorkspace | None:
        """Return workspace matching `workspace_id` and `user_id`, if any."""
        ...
