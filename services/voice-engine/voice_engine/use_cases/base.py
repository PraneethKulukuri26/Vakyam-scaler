"""Common typed contracts for extensible Vakyam voice Use Cases."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, Protocol, TypeVar

from voice_engine.application.transcription.dto import TranscriptionResult
from voice_engine.domain.processing.clarifications import (
    ClarificationAnswer,
    ClarificationOption,
    ClarificationQuestion,
    ClarificationReason,
    ClarificationRoundRecord,
)

TArtifact = TypeVar("TArtifact")
TConfig = TypeVar("TConfig")
TOperation = TypeVar("TOperation")

__all__ = [
    "ClarificationAnswer",
    "ClarificationOption",
    "ClarificationQuestion",
    "ClarificationReason",
    "ClarificationRoundRecord",
    "UseCaseDescriptor",
    "UseCaseExecutionStatus",
    "UseCaseId",
    "UseCaseInput",
    "UseCaseProviderMetadata",
    "UseCaseResult",
    "UseCaseUserContext",
    "UseCaseWorkspaceContext",
    "VoiceUseCaseHandler",
]


class UseCaseId(StrEnum):
    """Canonical identifiers for supported and future voice use cases."""

    CREATE_LIST = "CREATE_LIST"


class UseCaseExecutionStatus(StrEnum):
    """Structured processing outcomes emitted by a voice use-case handler."""

    READY_TO_APPLY = "READY_TO_APPLY"
    AWAITING_CLARIFICATION = "AWAITING_CLARIFICATION"
    NO_OP = "NO_OP"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class UseCaseDescriptor:
    """Public metadata describing a registered voice use case."""

    id: UseCaseId
    name: str
    description: str
    enabled: bool = True
    supports_incremental_updates: bool = True
    intelligence_ready: bool = False


@dataclass(frozen=True)
class UseCaseUserContext:
    """Typed authenticated user context supplied to a use-case handler."""

    user_id: str
    display_name: str
    primary_language: str | None = None
    secondary_languages: tuple[str, ...] = ()
    speaking_style: str | None = None
    work_domain: str | None = None
    preferred_output_goal: str | None = None
    frequent_terms: tuple[str, ...] = ()


@dataclass(frozen=True)
class UseCaseWorkspaceContext:
    """Typed workspace ownership and domain context supplied to a use-case handler."""

    workspace_id: str
    name: str
    purpose: str | None = None


@dataclass(frozen=True)
class UseCaseProviderMetadata:
    """Single authoritative telemetry contract carried on UseCaseResult."""

    provider_name: str
    model: str
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    request_id: str | None = None


@dataclass(frozen=True)
class UseCaseInput(Generic[TArtifact, TConfig]):
    """Strongly typed input passed to every registered VoiceUseCaseHandler."""

    transcription: TranscriptionResult
    user: UseCaseUserContext
    workspace: UseCaseWorkspaceContext
    config: TConfig
    existing_artifact: TArtifact | None = None
    clarification_history: tuple[ClarificationRoundRecord, ...] = ()
    context_hints: tuple[str, ...] = ()


@dataclass(frozen=True)
class UseCaseResult(Generic[TOperation]):
    """Strongly typed, persistence-agnostic output returned by a use-case handler."""

    use_case_id: UseCaseId
    status: UseCaseExecutionStatus
    proposed_operations: tuple[TOperation, ...] = ()
    summary: str = ""
    clarifications: tuple[ClarificationQuestion, ...] = ()
    suggested_title: str | None = None
    suggested_description: str | None = None
    provider_metadata: UseCaseProviderMetadata | None = None
    error_code: str | None = None
    error_message: str | None = None


class VoiceUseCaseHandler(Protocol[TArtifact, TConfig, TOperation]):
    """Contract every independent use-case module must satisfy."""

    @property
    def descriptor(self) -> UseCaseDescriptor:
        """Return descriptor metadata for registry discovery."""
        ...

    async def process(
        self,
        request: UseCaseInput[TArtifact, TConfig],
    ) -> UseCaseResult[TOperation]:
        """Interpret canonical Voice Engine output and propose validated operations."""
        ...
