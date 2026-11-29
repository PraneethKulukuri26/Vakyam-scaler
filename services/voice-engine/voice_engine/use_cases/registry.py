"""In-memory UseCaseRegistry for registering, resolving, and listing voice use cases."""

from voice_engine.core.errors import ApplicationError
from voice_engine.use_cases.base import UseCaseDescriptor, UseCaseId, VoiceUseCaseHandler


class UseCaseRegistry:
    """Registry decoupled from database persistence, recordings, and transactions."""

    def __init__(self) -> None:
        self._handlers: dict[UseCaseId, VoiceUseCaseHandler[object, object, object]] = {}

    def register(self, handler: VoiceUseCaseHandler[object, object, object]) -> None:
        """Register a use-case handler keyed by its descriptor.id."""
        uc_id = handler.descriptor.id
        if uc_id in self._handlers:
            raise ValueError(f"Use case '{uc_id.value}' is already registered.")
        self._handlers[uc_id] = handler

    def resolve(self, use_case_id: UseCaseId | str) -> VoiceUseCaseHandler[object, object, object]:
        """Resolve a registered handler by UseCaseId or string identifier."""
        try:
            key = use_case_id if isinstance(use_case_id, UseCaseId) else UseCaseId(use_case_id)
        except ValueError as exc:
            raise ApplicationError(
                f"Unknown voice use case '{use_case_id}'.",
                error_code="USE_CASE_NOT_FOUND",
                status_code=404,
            ) from exc

        handler = self._handlers.get(key)
        if handler is None:
            raise ApplicationError(
                f"Use case '{key.value}' is not enabled or registered.",
                error_code="USE_CASE_NOT_FOUND",
                status_code=404,
            )
        return handler

    def list_available(self) -> tuple[UseCaseDescriptor, ...]:
        """Return immutable descriptors for all registered use cases in registration order."""
        return tuple(handler.descriptor for handler in self._handlers.values())
