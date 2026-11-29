"""Provider-independent LLM Integration Service & error contracts."""

from voice_engine.application.intelligence.service import LLMIntegrationService
from voice_engine.use_cases.llm_exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMIntegrationError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMResponseError,
    LLMSafetyRefusalError,
    LLMTimeoutError,
    LLMUnavailableError,
)

__all__ = [
    "LLMAuthenticationError",
    "LLMConfigurationError",
    "LLMIntegrationError",
    "LLMIntegrationService",
    "LLMInvalidRequestError",
    "LLMRateLimitError",
    "LLMResponseError",
    "LLMSafetyRefusalError",
    "LLMTimeoutError",
    "LLMUnavailableError",
]
