"""Provider-neutral LLM ports separating Use Cases from outbound adapters."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMProviderCapabilities:
    """Capabilities exposed by the configured outbound structured intelligence provider."""

    provider_name: str
    model: str
    supports_strict_json_schema: bool = True
    max_output_tokens: int = 4096


@dataclass(frozen=True)
class LLMAttachment:
    """Binary input sent alongside the JSON payload (form photo or PDF)."""

    mime_type: str
    data: bytes


@dataclass(frozen=True)
class StructuredLLMRequest:
    """Structured intelligence request isolating static system prompts from untrusted JSON data."""

    system_prompt: str
    user_payload_json: str
    json_schema_json: str
    schema_name: str
    request_id: str | None = None
    timeout_seconds: float = 30.0
    temperature: float = 0.0
    max_output_tokens: int = 2048
    attachments: tuple[LLMAttachment, ...] = ()


@dataclass(frozen=True)
class StructuredLLMResponse:
    """Sanitized JSON output and provider telemetry returned by StructuredLLMClient."""

    raw_json_text: str
    provider_name: str
    model: str
    latency_ms: int
    request_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class StructuredLLMClient(Protocol):
    """Low-level outbound LLM adapter port (wrapped by LLMIntegrationService)."""

    @property
    def capabilities(self) -> LLMProviderCapabilities:
        """Return static capabilities metadata for the active LLM provider."""
        ...

    async def generate_structured(
        self,
        request: StructuredLLMRequest,
    ) -> StructuredLLMResponse:
        """Invoke adapter generation under request.timeout_seconds and cancellation."""
        ...


class LLMIntegrationServicePort(Protocol):
    """Use-case-facing LLM Integration Service port enforcing timeout, retry, and telemetry."""

    @property
    def is_configured(self) -> bool:
        """Return whether an outbound structured LLM provider is configured."""
        ...

    async def invoke_structured(
        self,
        request: StructuredLLMRequest,
    ) -> StructuredLLMResponse:
        """Execute structured generation through centralized policy enforcement."""
        ...
