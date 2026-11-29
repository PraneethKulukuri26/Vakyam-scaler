"""Template catalog (built-in + workspace templates) and template import (photo/PDF, XLSForm)."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from voice_engine.application.auth.dto import StoredUser
from voice_engine.application.auth.ports import UserAuthRepository
from voice_engine.application.forms.ports import (
    DocumentFormReader,
    FormDesigner,
    FormTemplateRepository,
    StoredTemplate,
    XLSFormConverter,
)
from voice_engine.core.errors import ApplicationError, ConflictError, ScalarBaseError
from voice_engine.domain.forms.exceptions import FormTemplateError, FormTemplateNotFoundError
from voice_engine.domain.forms.template import FormTemplate, parse_template
from voice_engine.domain.forms.template_sanitize import sanitize_template

logger = logging.getLogger(__name__)

MAX_IMPORT_BYTES = 10 * 1024 * 1024
_DOCUMENT_SIGNATURES = (
    (b"%PDF", "application/pdf"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def detect_document_type(data: bytes) -> str | None:
    """Identify a PDF or image by its first bytes (never trust the file name)."""
    for signature, mime in _DOCUMENT_SIGNATURES:
        if data.startswith(signature):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1"):
        return "image/heic"
    return None


class TemplateCatalog:
    """Resolves template keys to definitions for both built-in and workspace templates."""

    def __init__(
        self,
        *,
        builtin: Callable[[], tuple[FormTemplate, ...]],
        repository: FormTemplateRepository,
    ) -> None:
        self._builtin = builtin
        self._repo = repository

    def builtin(self) -> tuple[FormTemplate, ...]:
        return self._builtin()

    def get(
        self, key: str, version: int | None = None, *, user_id: str, allow_draft: bool = False
    ) -> FormTemplate:
        for template in self._builtin():
            if template.key == key and (version is None or template.version == version):
                return template
        stored = self._repo.get(key=key, user_id=user_id, version=version)
        if stored is None or (stored.status != "published" and not allow_draft):
            raise FormTemplateNotFoundError(key)
        return parse_template(stored.definition)

    def published_for(self, *, user_id: str) -> list[tuple[FormTemplate, StoredTemplate]]:
        """Every published form in the user's library (usable from any workspace)."""
        out = []
        for stored in self._repo.list_for_user(user_id=user_id):
            if stored.status == "published":
                try:
                    out.append((parse_template(stored.definition), stored))
                except FormTemplateError:
                    logger.warning("form_template_unparseable key=%s", stored.key)
        return out


class TemplateImportService:
    def __init__(
        self,
        *,
        repository: FormTemplateRepository,
        auth_repository: UserAuthRepository,
        reader: DocumentFormReader,
        xlsform: XLSFormConverter,
        designer: FormDesigner | None = None,
        read_timeout_seconds: float = 60.0,
    ) -> None:
        self._repo = repository
        self._auth = auth_repository
        self._reader = reader
        self._xlsform = xlsform
        self._designer = designer
        self._timeout = read_timeout_seconds

    # ------------------------------------------------------------ helpers

    def _require_workspace(self, workspace_id: str | None, user: StoredUser) -> str | None:
        """Validate the optional origin workspace (library uploads have none)."""
        if workspace_id is None:
            return None
        cleaned = workspace_id.strip()
        if self._auth.get_workspace_for_user(workspace_id=cleaned, user_id=user.id) is None:
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )
        return cleaned

    @staticmethod
    def _check_size(data: bytes) -> None:
        if not data:
            raise ApplicationError(
                "The file is empty.", error_code="FORM_IMPORT_EMPTY", status_code=422
            )
        if len(data) > MAX_IMPORT_BYTES:
            raise ApplicationError(
                "The file is too large (10 MB maximum).",
                error_code="FORM_IMPORT_TOO_LARGE",
                status_code=422,
            )

    def _save_draft(
        self,
        *,
        user: StoredUser,
        workspace_id: str | None,
        raw: dict[str, Any],
        notes: list[str],
        source: str,
        filename: str | None,
    ) -> StoredTemplate:
        key = f"c_{uuid4().hex[:12]}"
        fallback = (filename or "Imported form").rsplit(".", 1)[0][:80] or "Imported form"
        try:
            definition, cleanup_notes = sanitize_template(raw, key=key, fallback_title=fallback)
        except FormTemplateError as exc:
            raise ApplicationError(
                exc.message, error_code="FORM_IMPORT_NO_FIELDS", status_code=422
            ) from exc
        now = _now()
        return self._repo.save(
            StoredTemplate(
                key=key,
                version=1,
                user_id=user.id,
                workspace_id=workspace_id,
                status="draft",
                source=source,
                source_filename=(filename or "")[:200] or None,
                definition=definition,
                notes=tuple([*notes, *cleanup_notes][:40]),
                created_at=now,
                updated_at=now,
                published_at=None,
            )
        )

    def _owned(self, key: str, user: StoredUser) -> StoredTemplate:
        stored = self._repo.get(key=key.strip(), user_id=user.id)
        if stored is None:
            raise FormTemplateNotFoundError(key)
        return stored

    # ------------------------------------------------------------ imports

    async def import_document(
        self, *, user: StoredUser, workspace_id: str | None, filename: str | None, data: bytes
    ) -> StoredTemplate:
        ws = self._require_workspace(workspace_id, user)
        self._check_size(data)
        mime = detect_document_type(data)
        if mime is None:
            raise ApplicationError(
                "Upload a photo (JPG, PNG, WEBP) or a PDF of the form.",
                error_code="FORM_IMPORT_UNSUPPORTED_FILE",
                status_code=422,
            )
        if not self._reader.is_configured:
            from voice_engine.application.forms.service import FormIntelligenceUnavailableError

            raise FormIntelligenceUnavailableError()
        language = user.dictionary.primary_language if user.dictionary else None
        try:
            extracted = await asyncio.wait_for(
                self._reader.read(data=data, mime_type=mime, language=language),
                timeout=self._timeout,
            )
        except TimeoutError as exc:
            raise ApplicationError(
                "Reading the form took too long. Try a clearer photo or fewer pages.",
                error_code="FORM_IMPORT_TIMEOUT",
                status_code=422,
            ) from exc
        if extracted.definition is None:
            raise ApplicationError(
                extracted.not_a_form_reason or "This doesn't look like a form.",
                error_code="FORM_IMPORT_NOT_A_FORM",
                status_code=422,
            )
        return self._save_draft(
            user=user,
            workspace_id=ws,
            raw=extracted.definition,
            notes=list(extracted.notes),
            source="document",
            filename=filename,
        )

    def import_xlsform(
        self, *, user: StoredUser, workspace_id: str | None, filename: str | None, data: bytes
    ) -> StoredTemplate:
        ws = self._require_workspace(workspace_id, user)
        self._check_size(data)
        if not data.startswith(b"PK\x03\x04"):
            raise ApplicationError(
                "Upload an XLSForm Excel file (.xlsx) from ODK, KoboToolbox, or SurveyCTO.",
                error_code="FORM_IMPORT_UNSUPPORTED_FILE",
                status_code=422,
            )
        try:
            raw, notes = self._xlsform.convert(data)
        except ScalarBaseError:
            raise
        except Exception as exc:  # noqa: BLE001 - malformed spreadsheets raise many error types
            raise ApplicationError(
                "This spreadsheet is not a valid XLSForm (needs a 'survey' sheet).",
                error_code="FORM_IMPORT_INVALID_XLSFORM",
                status_code=422,
            ) from exc
        return self._save_draft(
            user=user, workspace_id=ws, raw=raw, notes=notes, source="xlsform", filename=filename
        )

    async def design_from_description(
        self, *, user: StoredUser, description: str, workspace_id: str | None = None
    ) -> StoredTemplate:
        """Create a draft form from a spoken or typed description of what to collect."""
        ws = self._require_workspace(workspace_id, user)
        text = (description or "").strip()
        if len(text) < 8:
            raise ApplicationError(
                "Tell us what the form should ask, for example: name, age, village, "
                "and for each child their school.",
                error_code="FORM_DESIGN_TOO_SHORT",
                status_code=422,
            )
        if len(text) > 6000:
            text = text[:6000]
        if self._designer is None or not self._designer.is_configured:
            from voice_engine.application.forms.service import FormIntelligenceUnavailableError

            raise FormIntelligenceUnavailableError()
        language = user.dictionary.primary_language if user.dictionary else None
        try:
            designed = await asyncio.wait_for(
                self._designer.design(description=text, language=language), timeout=self._timeout
            )
        except TimeoutError as exc:
            raise ApplicationError(
                "Designing the form took too long. Please try again.",
                error_code="FORM_IMPORT_TIMEOUT",
                status_code=422,
            ) from exc
        if designed.definition is None:
            raise ApplicationError(
                designed.not_a_form_reason
                or "We could not tell which questions the form should have.",
                error_code="FORM_DESIGN_UNCLEAR",
                status_code=422,
            )
        snippet = text[:160] + ("…" if len(text) > 160 else "")
        notes = [f'Made from what you said: "{snippet}"']
        return self._save_draft(
            user=user,
            workspace_id=ws,
            raw=designed.definition,
            notes=[*notes, *designed.notes],
            source="voice",
            filename=None,
        )

    # ------------------------------------------------------------ library

    def library(self, *, user: StoredUser) -> tuple[list[StoredTemplate], dict[str, int]]:
        """All of the user's forms (drafts and published) plus how often each was filled."""
        stored = self._repo.list_for_user(user_id=user.id)
        return stored, self._repo.submission_counts(user_id=user.id)

    def list_drafts(self, *, user: StoredUser) -> list[StoredTemplate]:
        return [t for t in self._repo.list_for_user(user_id=user.id) if t.status == "draft"]

    # ------------------------------------------------------------ review

    def get(self, *, user: StoredUser, key: str) -> StoredTemplate:
        return self._owned(key, user)

    def update_draft(
        self, *, user: StoredUser, key: str, definition: dict[str, Any]
    ) -> StoredTemplate:
        stored = self._owned(key, user)
        if stored.status != "draft":
            raise ConflictError(
                "Published forms cannot be edited.", error_code="FORM_TEMPLATE_PUBLISHED"
            )
        fallback = stored.source_filename or "Imported form"
        try:
            cleaned, notes = sanitize_template(definition, key=stored.key, fallback_title=fallback)
        except FormTemplateError as exc:
            raise ApplicationError(
                exc.message, error_code="FORM_TEMPLATE_INVALID", status_code=422
            ) from exc
        return self._repo.save(
            replace(stored, definition=cleaned, notes=tuple(notes), updated_at=_now())
        )

    def publish(self, *, user: StoredUser, key: str) -> StoredTemplate:
        stored = self._owned(key, user)
        if stored.status == "published":
            return stored
        parse_template(stored.definition)
        now = _now()
        return self._repo.save(
            replace(stored, status="published", published_at=now, updated_at=now)
        )

    def delete(self, *, user: StoredUser, key: str) -> None:
        stored = self._owned(key, user)
        if self._repo.submission_count(key=stored.key, user_id=user.id) > 0:
            raise ConflictError(
                "This form already has filled copies, so it cannot be deleted.",
                error_code="FORM_TEMPLATE_IN_USE",
            )
        self._repo.delete(key=stored.key, user_id=user.id)
