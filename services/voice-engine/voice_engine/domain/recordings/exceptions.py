"""Pure domain exceptions for recording persistence, lifecycle, and provenance."""

from typing import Any

from voice_engine.core.errors import ApplicationError, ConflictError, InfrastructureError


class RecordingDomainError(ApplicationError):
    """Raised when recording domain invariants or options are violated."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "RECORDING_VALIDATION_ERROR",
        status_code: int = 422,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=status_code,
            details=details,
        )


class RecordingNotFoundError(ApplicationError):
    """Raised when a recording is absent, inaccessible to caller, or pending deletion."""

    def __init__(
        self,
        message: str = "Recording not found or you do not have access to it.",
    ) -> None:
        super().__init__(message, error_code="RECORDING_NOT_FOUND", status_code=404)


class RecordingDeletionPendingError(ConflictError):
    """Raised when transcription or access collides with active recording/parent deletion."""

    def __init__(
        self,
        message: str = "Recording or parent workspace/account deletion is already in progress.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, error_code="RECORDING_DELETION_IN_PROGRESS")
        self.details = details


class WorkspaceDeletionInProgressError(ConflictError):
    """Raised when upload or list access targets a workspace currently being deleted."""

    def __init__(
        self,
        message: str = "Workspace deletion is currently in progress.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, error_code="WORKSPACE_DELETION_IN_PROGRESS")
        self.details = details


class UserDeletionInProgressError(ConflictError):
    """Raised when creation or workspace cleanup is superseded by user account deletion."""

    def __init__(
        self,
        message: str = "User account deletion is currently in progress.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, error_code="USER_DELETION_IN_PROGRESS")
        self.details = details


class RecordingTranscriptionInProgressError(ConflictError):
    """Raised when concurrent transcription or deletion targets a TRANSCRIBING recording."""

    def __init__(
        self,
        message: str = "A transcription attempt is already in progress for this recording.",
    ) -> None:
        super().__init__(message, error_code="RECORDING_TRANSCRIPTION_IN_PROGRESS")


class RecordingAlreadyTranscribedError(ConflictError):
    """Raised when re-transcribing a completed recording without force=True."""

    def __init__(
        self,
        message: str = (
            "Recording has already been transcribed. Set force=true to run a new attempt."
        ),
    ) -> None:
        super().__init__(message, error_code="RECORDING_ALREADY_TRANSCRIBED")


class RecordingUploadInProgressError(ConflictError):
    """Raised when workspace or user deletion collides with active upload or upload cleanup."""

    def __init__(
        self,
        message: str = "Cannot delete workspace or user while uploads are still in progress.",
    ) -> None:
        super().__init__(message, error_code="RECORDING_UPLOAD_IN_PROGRESS")


class RecordingWriteConflictError(ConflictError):
    """Raised when two storage writers concurrently target the same storage key."""

    def __init__(
        self,
        message: str = "Conflicting write operation for the same recording storage key.",
    ) -> None:
        super().__init__(message, error_code="RECORDING_WRITE_CONFLICT")


class InvalidRecordingTransitionError(ConflictError):
    """Raised when a recording lifecycle transition is invalid from the current status."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="INVALID_RECORDING_STATE")


class RecordingLinkConflictError(ConflictError):
    """Raised when creating a duplicate or contradictory list-recording link."""

    def __init__(
        self,
        message: str = "This recording link already exists for the target list.",
    ) -> None:
        super().__init__(message, error_code="RECORDING_LINK_CONFLICT")


class RecordingLinkValidationError(ApplicationError):
    """Raised when recording-to-list provenance rules or restrictions are violated."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "RECORDING_LINK_INVALID",
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=422)


class RecordingStorageError(InfrastructureError):
    """Raised when durable recording storage I/O fails without exposing host paths."""

    def __init__(
        self,
        message: str = "Durable recording storage operation failed.",
        *,
        error_code: str = "RECORDING_STORAGE_ERROR",
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=503)
