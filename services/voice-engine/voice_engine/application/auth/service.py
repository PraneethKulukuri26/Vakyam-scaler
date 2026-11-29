"""Pure Python real authentication service backed by UserAuthRepository."""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from voice_engine.application.auth.dto import (
    AuthSessionResult,
    IdentifyAccountResult,
    StoredUser,
    StoredVoiceRecord,
    StoredWorkspace,
    VoiceProfileDictionaryDTO,
)
from voice_engine.application.auth.ports import UserAuthRepository
from voice_engine.core.errors import ApplicationError, ConflictError, UnauthorizedError

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_PHONE_RE = re.compile(r"^\+?[0-9]{10,15}$")

_ALLOWED_LANGUAGES = frozenset({"te", "hi", "ta", "kn", "ml", "mr", "bn", "en", "other"})
_ALLOWED_STYLES = frozenset({"everyday_codemix", "mostly_regional", "mostly_english"})
_ALLOWED_DOMAINS = frozenset(
    {
        "automotive_workshop",
        "retail_shop",
        "field_operations",
        "healthcare",
        "agriculture",
        "education",
        "office_enterprise",
        "developer_saas",
    }
)
_ALLOWED_GOALS = frozenset({"clean_notes", "structured_forms", "quick_reminders", "team_updates"})
_ALLOWED_ENVIRONMENTS = frozenset(
    {"shop_floor_counter", "outdoor_field", "quiet_indoor", "on_the_move"}
)


def normalize_and_validate_identifier(raw_identifier: str) -> str:
    """Validate and normalize an email address or mobile phone number."""
    cleaned = raw_identifier.strip()
    if not cleaned:
        raise ApplicationError(
            "Please enter your email address or mobile number.",
            error_code="INVALID_IDENTIFIER",
            status_code=422,
        )

    if "@" in cleaned:
        lowered = cleaned.lower()
        if not _EMAIL_RE.fullmatch(lowered):
            raise ApplicationError(
                "Please enter a valid email address (for example, name@example.com).",
                error_code="INVALID_IDENTIFIER",
                status_code=422,
            )
        return lowered

    compact_phone = re.sub(r"[\s()-]+", "", cleaned)
    if not _PHONE_RE.fullmatch(compact_phone):
        raise ApplicationError(
            "Please enter a valid email address or a 10–15 digit mobile number.",
            error_code="INVALID_IDENTIFIER",
            status_code=422,
        )
    return compact_phone


def validate_password(password: str) -> str:
    """Enforce realistic password length bounds with clear error messages."""
    if not password or not password.strip():
        raise ApplicationError(
            "Password is required.",
            error_code="INVALID_PASSWORD",
            status_code=422,
        )
    if len(password) < 8:
        raise ApplicationError(
            "Password must be at least 8 characters long.",
            error_code="WEAK_PASSWORD",
            status_code=422,
        )
    if len(password) > 128:
        raise ApplicationError(
            "Password must not exceed 128 characters.",
            error_code="INVALID_PASSWORD",
            status_code=422,
        )
    return password


def hash_password(password: str) -> str:
    """Hash a password using memory-hard scrypt with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    n_cost, r_cost, p_cost = 16384, 8, 1
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n_cost,
        r=r_cost,
        p=p_cost,
        dklen=64,
    )
    return f"scrypt${n_cost}${r_cost}${p_cost}${salt.hex()}${derived.hex()}"


def verify_password(candidate: str, stored_hash: str) -> bool:
    """Verify candidate password against stored scrypt hash in constant time."""
    try:
        scheme, n_str, r_str, p_str, salt_hex, expected_hex = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        derived = hashlib.scrypt(
            candidate.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=64,
        )
        return hmac.compare_digest(derived, bytes.fromhex(expected_hex))
    except (ValueError, TypeError):
        return False


def hash_session_token(raw_token: str) -> str:
    """Hash an opaque bearer token with SHA-256 before persistence/lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _derive_default_name(identifier: str) -> str:
    if "@" in identifier:
        local = identifier.split("@", 1)[0]
        cleaned = re.sub(r"[._-]+", " ", local).strip()
        return cleaned.title() if cleaned else "Vakyam User"
    digits = re.sub(r"\D", "", identifier)
    return f"User ••{digits[-4:]}" if len(digits) >= 4 else "Vakyam User"


class AuthService:
    """Orchestrates real user account registration, login, sessions, and voice profile data."""

    def __init__(
        self,
        *,
        repository: UserAuthRepository,
        session_ttl_hours: int = 168,
    ) -> None:
        self._repo = repository
        self._session_ttl_hours = session_ttl_hours

    def identify(self, raw_identifier: str) -> IdentifyAccountResult:
        """Normalize email/phone and return registration status without harsh 404 errors."""
        normalized = normalize_and_validate_identifier(raw_identifier)
        existing = self._repo.get_user_by_identifier(normalized)
        return IdentifyAccountResult(
            normalized_identifier=normalized,
            registered=existing is not None,
        )

    def register(
        self,
        *,
        raw_identifier: str,
        password: str,
        display_name: str | None = None,
    ) -> AuthSessionResult:
        """Register a new account with hashed password in SQLite and open a session."""
        normalized = normalize_and_validate_identifier(raw_identifier)
        valid_password = validate_password(password)

        if self._repo.get_user_by_identifier(normalized) is not None:
            raise ConflictError(
                "An account with this email or mobile number already exists. "
                "Please sign in with your password.",
                error_code="ACCOUNT_ALREADY_EXISTS",
            )

        cleaned_name = (display_name or "").strip() or _derive_default_name(normalized)
        if len(cleaned_name) > 80:
            raise ApplicationError(
                "Display name must not exceed 80 characters.",
                error_code="INVALID_DISPLAY_NAME",
                status_code=422,
            )

        now = datetime.now(UTC)
        user = self._repo.create_user(
            user_id=f"usr_{uuid4().hex[:20]}",
            identifier=normalized,
            display_name=cleaned_name,
            password_hash=hash_password(valid_password),
            created_at=now.isoformat(),
        )
        return self._issue_session(user, now=now)

    def login(self, *, raw_identifier: str, password: str) -> AuthSessionResult:
        """Authenticate an existing account against SQLite credentials."""
        normalized = normalize_and_validate_identifier(raw_identifier)
        if not password:
            raise ApplicationError(
                "Please enter your password to sign in.",
                error_code="INVALID_PASSWORD",
                status_code=422,
            )

        record = self._repo.get_user_by_identifier(normalized)
        if record is None:
            # Never auto-login an unregistered user; direct them accurately.
            raise UnauthorizedError(
                "No account matches these credentials. "
                "Please check your details or create an account.",
                error_code="INVALID_CREDENTIALS",
            )

        user, password_hash = record
        if not verify_password(password, password_hash):
            raise UnauthorizedError(
                "Incorrect password. Please check your password and try again.",
                error_code="INVALID_CREDENTIALS",
            )

        return self._issue_session(user, now=datetime.now(UTC))

    def authenticate_token(self, raw_token: str | None) -> StoredUser:
        """Resolve an active, unrevoked, unexpired session bearer token."""
        if not raw_token or not raw_token.strip():
            raise UnauthorizedError(
                "Authentication is required. Please sign in to continue.",
                error_code="AUTHENTICATION_REQUIRED",
            )

        token_hash = hash_session_token(raw_token.strip())
        found = self._repo.get_session_and_user(token_hash)
        if found is None:
            raise UnauthorizedError(
                "Your session is invalid or has ended. Please sign in again.",
                error_code="INVALID_SESSION",
            )

        session, user = found
        if session.revoked_at is not None:
            raise UnauthorizedError(
                "You have signed out of this session. Please sign in again.",
                error_code="SESSION_REVOKED",
            )

        expires_at = datetime.fromisoformat(session.expires_at)
        if expires_at <= datetime.now(UTC):
            raise UnauthorizedError(
                "Your session has expired. Please sign in again.",
                error_code="SESSION_EXPIRED",
            )

        return user

    def logout(self, raw_token: str | None) -> None:
        """Revoke the active session token in SQLite if provided."""
        if not raw_token or not raw_token.strip():
            return
        token_hash = hash_session_token(raw_token.strip())
        self._repo.revoke_session(token_hash, revoked_at=datetime.now(UTC).isoformat())

    def save_profile_dictionary(
        self,
        *,
        user: StoredUser,
        display_name: str | None,
        primary_language: str,
        secondary_languages: list[str],
        speaking_style: str,
        work_domain: str,
        preferred_output_goal: str,
        speaking_environments: list[str],
        frequent_terms: list[str],
    ) -> StoredUser:
        """Validate and persist generalized onboarding answers as a structured dictionary."""
        if primary_language not in _ALLOWED_LANGUAGES:
            raise ApplicationError(
                f"Unsupported primary language '{primary_language}'.",
                error_code="INVALID_PROFILE_DICTIONARY",
                status_code=422,
            )
        if speaking_style not in _ALLOWED_STYLES:
            raise ApplicationError(
                f"Unsupported speaking style '{speaking_style}'.",
                error_code="INVALID_PROFILE_DICTIONARY",
                status_code=422,
            )
        if work_domain not in _ALLOWED_DOMAINS:
            raise ApplicationError(
                f"Unsupported work domain '{work_domain}'.",
                error_code="INVALID_PROFILE_DICTIONARY",
                status_code=422,
            )
        if preferred_output_goal not in _ALLOWED_GOALS:
            raise ApplicationError(
                f"Unsupported preferred output goal '{preferred_output_goal}'.",
                error_code="INVALID_PROFILE_DICTIONARY",
                status_code=422,
            )

        dedup_envs = list(dict.fromkeys(e.strip() for e in speaking_environments if e.strip()))
        if not dedup_envs or any(e not in _ALLOWED_ENVIRONMENTS for e in dedup_envs):
            raise ApplicationError(
                "Select at least one valid speaking environment.",
                error_code="INVALID_PROFILE_DICTIONARY",
                status_code=422,
            )

        dedup_secondary = [
            lang
            for lang in dict.fromkeys(s.strip() for s in secondary_languages if s.strip())
            if lang != primary_language and lang in _ALLOWED_LANGUAGES
        ]
        cleaned_terms = list(
            dict.fromkeys(term.strip() for term in frequent_terms if term.strip())
        )[:50]

        resolved_name = (display_name or "").strip() or user.display_name
        if len(resolved_name) > 80:
            raise ApplicationError(
                "Display name must not exceed 80 characters.",
                error_code="INVALID_DISPLAY_NAME",
                status_code=422,
            )

        now_iso = datetime.now(UTC).isoformat()
        dictionary = VoiceProfileDictionaryDTO(
            primary_language=primary_language,
            secondary_languages=dedup_secondary,
            speaking_style=speaking_style,
            work_domain=work_domain,
            preferred_output_goal=preferred_output_goal,
            speaking_environments=dedup_envs,
            frequent_terms=cleaned_terms,
            updated_at=now_iso,
        )
        return self._repo.upsert_profile_dictionary(
            user_id=user.id,
            display_name=resolved_name,
            dictionary=dictionary.to_dict(),
        )

    def list_records(self, user_id: str) -> list[StoredVoiceRecord]:
        """Fetch persisted voice records for the authenticated user."""
        return self._repo.list_user_records(user_id)

    def list_workspaces(self, user_id: str) -> list[StoredWorkspace]:
        """Fetch persisted workspaces for the authenticated user."""
        return self._repo.list_user_workspaces(user_id)

    def create_workspace(
        self,
        *,
        user_id: str,
        name: str,
    ) -> StoredWorkspace:
        """Validate workspace name and create a persistent workspace for the user."""
        cleaned_name = re.sub(r"\s+", " ", name).strip()
        if not cleaned_name:
            raise ApplicationError(
                "Please enter a name for your workspace.",
                error_code="INVALID_WORKSPACE_NAME",
                status_code=422,
            )
        if len(cleaned_name) < 2:
            raise ApplicationError(
                "Workspace name must be at least 2 characters long.",
                error_code="INVALID_WORKSPACE_NAME",
                status_code=422,
            )
        if len(cleaned_name) > 60:
            raise ApplicationError(
                "Workspace name must not exceed 60 characters.",
                error_code="INVALID_WORKSPACE_NAME",
                status_code=422,
            )

        now_iso = datetime.now(UTC).isoformat()
        return self._repo.create_workspace(
            workspace_id=f"ws_{uuid4().hex[:20]}",
            user_id=user_id,
            name=cleaned_name,
            name_normalized=cleaned_name.casefold(),
            purpose=None,
            created_at=now_iso,
        )

    def get_workspace(self, *, user_id: str, workspace_id: str) -> StoredWorkspace:
        """Load one workspace belonging strictly to `user_id`."""
        cleaned_id = workspace_id.strip()
        workspace = (
            self._repo.get_workspace_for_user(workspace_id=cleaned_id, user_id=user_id)
            if cleaned_id
            else None
        )
        if workspace is None:
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )
        return workspace

    def _issue_session(self, user: StoredUser, *, now: datetime) -> AuthSessionResult:
        raw_token = secrets.token_urlsafe(32)
        expires_at = (now + timedelta(hours=self._session_ttl_hours)).isoformat()
        self._repo.create_session(
            session_id=f"ses_{uuid4().hex[:20]}",
            user_id=user.id,
            token_hash=hash_session_token(raw_token),
            expires_at=expires_at,
            created_at=now.isoformat(),
        )
        return AuthSessionResult(
            user=user,
            access_token=raw_token,
            expires_at=expires_at,
        )
