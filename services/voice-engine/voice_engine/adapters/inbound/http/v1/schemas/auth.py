"""Pydantic HTTP v1 contracts for real user authentication, profile dictionary, and records."""

from pydantic import BaseModel, Field

from voice_engine.application.auth.dto import StoredUser, StoredVoiceRecord, StoredWorkspace


class IdentifyRequest(BaseModel):
    """Identifier lookup payload checking whether email/phone is registered."""

    identifier: str = Field(..., min_length=1, max_length=254)


class IdentifyResponse(BaseModel):
    """Lookup response without leaking error state on unregistered accounts."""

    success: bool = True
    normalized_identifier: str
    registered: bool


class RegisterRequest(BaseModel):
    """Account registration payload with password and optional display name."""

    identifier: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)
    display_name: str | None = Field(default=None, max_length=80)


class LoginRequest(BaseModel):
    """Account sign-in payload with password verification."""

    identifier: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class VoiceProfileDictionaryPayload(BaseModel):
    """Generalized onboarding preference dictionary."""

    primary_language: str
    secondary_languages: list[str] = Field(default_factory=list)
    speaking_style: str
    work_domain: str
    preferred_output_goal: str
    speaking_environments: list[str] = Field(min_length=1)
    frequent_terms: list[str] = Field(default_factory=list)
    updated_at: str | None = None


class SaveProfileRequest(BaseModel):
    """Request body for saving or updating onboarding preferences."""

    display_name: str | None = Field(default=None, max_length=80)
    dictionary: VoiceProfileDictionaryPayload


class PublicUserData(BaseModel):
    """Authenticated user payload (never exposes password hash)."""

    id: str
    identifier: str
    display_name: str
    onboarding_completed: bool
    created_at: str
    updated_at: str
    dictionary: VoiceProfileDictionaryPayload | None = None

    @classmethod
    def from_stored(cls, user: StoredUser) -> "PublicUserData":
        """Map application StoredUser entity to public HTTP DTO."""
        dict_payload = (
            VoiceProfileDictionaryPayload(
                primary_language=user.dictionary.primary_language,
                secondary_languages=user.dictionary.secondary_languages,
                speaking_style=user.dictionary.speaking_style,
                work_domain=user.dictionary.work_domain,
                preferred_output_goal=user.dictionary.preferred_output_goal,
                speaking_environments=user.dictionary.speaking_environments,
                frequent_terms=user.dictionary.frequent_terms,
                updated_at=user.dictionary.updated_at,
            )
            if user.dictionary is not None
            else None
        )
        return cls(
            id=user.id,
            identifier=user.identifier,
            display_name=user.display_name,
            onboarding_completed=user.onboarding_completed,
            created_at=user.created_at,
            updated_at=user.updated_at,
            dictionary=dict_payload,
        )


class AuthSessionResponse(BaseModel):
    """Response returned on successful login or registration."""

    success: bool = True
    access_token: str
    token_type: str = "Bearer"
    expires_at: str
    user: PublicUserData


class UserProfileResponse(BaseModel):
    """Authenticated user profile response."""

    success: bool = True
    user: PublicUserData


class LogoutResponse(BaseModel):
    """Session revocation confirmation."""

    success: bool = True
    message: str = "Signed out successfully."


class PublicVoiceRecord(BaseModel):
    """Persisted user voice record."""

    id: str
    title: str
    language: str
    transcript: str
    duration_ms: int | None
    created_at: str

    @classmethod
    def from_stored(cls, rec: StoredVoiceRecord) -> "PublicVoiceRecord":
        """Map StoredVoiceRecord to public JSON."""
        return cls(
            id=rec.id,
            title=rec.title,
            language=rec.language,
            transcript=rec.transcript,
            duration_ms=rec.duration_ms,
            created_at=rec.created_at,
        )


class VoiceRecordsListResponse(BaseModel):
    """Authenticated user's persisted voice records."""

    success: bool = True
    records: list[PublicVoiceRecord]


class CreateWorkspaceRequest(BaseModel):
    """Payload to create a named workspace for the signed-in user."""

    name: str = Field(..., min_length=1, max_length=80)


class PublicWorkspace(BaseModel):
    """Persisted user workspace metadata."""

    id: str
    name: str
    purpose: str | None = None
    created_at: str
    updated_at: str

    @classmethod
    def from_stored(cls, ws: StoredWorkspace) -> "PublicWorkspace":
        """Map StoredWorkspace entity to public HTTP JSON."""
        return cls(
            id=ws.id,
            name=ws.name,
            purpose=ws.purpose,
            created_at=ws.created_at,
            updated_at=ws.updated_at,
        )


class WorkspaceResponse(BaseModel):
    """Single workspace payload."""

    success: bool = True
    workspace: PublicWorkspace


class WorkspacesListResponse(BaseModel):
    """Authenticated user's list of workspaces."""

    success: bool = True
    workspaces: list[PublicWorkspace]
