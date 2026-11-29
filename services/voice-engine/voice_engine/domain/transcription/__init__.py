"""Provider-independent transcription domain contracts, models, and errors."""

from voice_engine.domain.transcription.entities import (
    ProviderTranscript,
    TranscriptSegment,
)
from voice_engine.domain.transcription.exceptions import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderInvalidRequestError,
    ProviderQuotaExceededError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    UnsupportedProviderCapabilityError,
)
from voice_engine.domain.transcription.ports import STTProvider
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)

__all__ = [
    "ProviderAuthenticationError",
    "ProviderCapabilities",
    "ProviderConfigurationError",
    "ProviderInvalidRequestError",
    "ProviderQuotaExceededError",
    "ProviderRateLimitError",
    "ProviderResponseError",
    "ProviderTimeoutError",
    "ProviderTranscript",
    "ProviderUnavailableError",
    "STTProvider",
    "TranscriptSegment",
    "TranscriptionMode",
    "TranscriptionOptions",
    "UnsupportedProviderCapabilityError",
]
