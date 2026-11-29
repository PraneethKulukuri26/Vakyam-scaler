"""Pure-Python errors for the forms domain."""

from voice_engine.core.errors import ApplicationError, ConflictError


class FormDomainError(ApplicationError):
    """Base class for form validation and lookup errors."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "FORM_VALIDATION_ERROR",
        status_code: int = 422,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=status_code, details=details)


class FormTemplateError(FormDomainError):
    """A template definition is invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="FORM_TEMPLATE_INVALID", status_code=500)


class FormTemplateNotFoundError(FormDomainError):
    def __init__(self, key: str) -> None:
        super().__init__(
            f"Form template '{key}' was not found.",
            error_code="FORM_TEMPLATE_NOT_FOUND",
            status_code=404,
        )


class FormSubmissionNotFoundError(FormDomainError):
    def __init__(self) -> None:
        super().__init__(
            "Form not found or you do not have access to it.",
            error_code="FORM_NOT_FOUND",
            status_code=404,
        )


class FormRevisionConflictError(ConflictError):
    def __init__(self, *, expected: int, actual: int) -> None:
        super().__init__(
            "This form was changed elsewhere. Reload and try again.",
            error_code="FORM_REVISION_CONFLICT",
        )
        self.details = {"expected_revision": expected, "actual_revision": actual}


class FormStateConflictError(ConflictError):
    """The form's state does not allow this action (already submitted, nothing to undo)."""


class FormPathError(FormDomainError):
    """A value path does not exist in the template or the submission."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="FORM_PATH_INVALID")


class FormSubmitBlockedError(FormDomainError):
    def __init__(self, error_count: int) -> None:
        super().__init__(
            f"The form has {error_count} problem(s) to fix before submitting.",
            error_code="FORM_SUBMIT_BLOCKED",
            status_code=422,
            details={"error_count": error_count},
        )
