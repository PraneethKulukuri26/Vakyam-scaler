"""Pure domain exception hierarchy for Phase 3 processing runs and clarifications."""


class ProcessingDomainError(Exception):
    """Base domain exception independent of web frameworks and persistence adapters."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "PROCESSING_DOMAIN_ERROR",
        details: dict[str, str | int] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.details = details


class ProcessingRunNotFoundError(ProcessingDomainError):
    """Raised when a processing run does not exist or is inaccessible to the caller."""

    def __init__(self, message: str = "Processing run not found.") -> None:
        super().__init__(message, error_code="PROCESSING_RUN_NOT_FOUND")


class ProcessingIdempotencyConflictError(ProcessingDomainError):
    """Raised when an idempotency key is reused with a different canonical request payload."""

    def __init__(
        self,
        message: str = "Idempotency key has already been used with a different request payload.",
        *,
        run_id: str | None = None,
    ) -> None:
        details: dict[str, str | int] | None = {"run_id": run_id} if run_id else None
        super().__init__(message, error_code="IDEMPOTENCY_KEY_CONFLICT", details=details)


class ProcessingInProgressError(ProcessingDomainError):
    """Raised when an identical idempotency key hits an active RUNNING execution."""

    def __init__(
        self,
        message: str = "A processing run for this idempotency key is already in progress.",
        *,
        run_id: str | None = None,
    ) -> None:
        details: dict[str, str | int] | None = {"run_id": run_id} if run_id else None
        super().__init__(message, error_code="PROCESSING_IN_PROGRESS", details=details)


class ProcessingLeaseLostError(ProcessingDomainError):
    """Raised when a stale worker's execution token has been fenced by recovery or transition."""

    def __init__(
        self,
        message: str = "Processing execution lease was superseded before completion.",
    ) -> None:
        super().__init__(message, error_code="PROCESSING_LEASE_LOST")


class ProcessingStateConflictError(ProcessingDomainError):
    """Raised when an operation is invalid for the run's current lifecycle status."""

    def __init__(
        self,
        message: str = "Operation is not valid for the processing run's current status.",
    ) -> None:
        super().__init__(message, error_code="INVALID_PROCESSING_STATE")


class ProcessingStaleRevisionError(ProcessingDomainError):
    """Raised when the target list revision advanced past base_revision before completion."""

    def __init__(
        self,
        message: str = (
            "The target list changed while processing or clarification was pending. "
            "Please re-evaluate against the latest list revision."
        ),
        *,
        expected_revision: int | None = None,
        actual_revision: int | None = None,
    ) -> None:
        details: dict[str, str | int] = {}
        if expected_revision is not None:
            details["expected_revision"] = expected_revision
        if actual_revision is not None:
            details["actual_revision"] = actual_revision
        super().__init__(
            message,
            error_code="STALE_LIST_REVISION",
            details=details or None,
        )


class ProcessingClarificationExpiredError(ProcessingDomainError):
    """Raised when attempting to clarify a run past its clarification TTL."""

    def __init__(
        self,
        message: str = ("Clarification window has expired. Please start a new processing run."),
    ) -> None:
        super().__init__(message, error_code="CLARIFICATION_EXPIRED")


class ClarificationValidationError(ProcessingDomainError):
    """Raised when submitted clarification answers are malformed, incomplete, or mismatched."""

    def __init__(
        self,
        message: str = "Submitted clarification answers are invalid.",
    ) -> None:
        super().__init__(message, error_code="INVALID_CLARIFICATION_ANSWER")


class ClarificationLimitExceededError(ProcessingDomainError):
    """Raised when clarification rounds exceed the maximum allowed per run."""

    def __init__(
        self,
        message: str = "Maximum clarification rounds reached for this processing run.",
    ) -> None:
        super().__init__(message, error_code="CLARIFICATION_LIMIT_EXCEEDED")


class RecordingNotReadyForProcessingError(ProcessingDomainError):
    """Raised when a recording or pinned attempt has no succeeded transcription available."""

    def __init__(
        self,
        message: str = "Recording does not have a completed transcription attempt.",
        *,
        error_code: str = "RECORDING_NOT_TRANSCRIBED",
    ) -> None:
        super().__init__(message, error_code=error_code)
