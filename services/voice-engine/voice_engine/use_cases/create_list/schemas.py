"""Typed configuration and proposal contracts for the CREATE_LIST use case."""

from dataclasses import dataclass

from voice_engine.domain.lists.entities import normalize_name
from voice_engine.domain.lists.operations import ListOperation
from voice_engine.domain.processing.clarifications import ClarificationQuestion
from voice_engine.use_cases.base import UseCaseProviderMetadata


@dataclass(frozen=True)
class CreateListConfig:
    """Typed execution options for CREATE_LIST."""

    default_category_name: str = "General"
    default_list_title: str = "Voice List"
    allow_auto_rename: bool = True
    preserve_original_language: bool = True

    def __post_init__(self) -> None:
        normalized_cat = normalize_name(
            self.default_category_name,
            field_label="Default category name",
            max_length=80,
        )
        normalized_title = normalize_name(
            self.default_list_title,
            field_label="Default list title",
            max_length=120,
        )
        object.__setattr__(self, "default_category_name", normalized_cat)
        object.__setattr__(self, "default_list_title", normalized_title)


@dataclass(frozen=True)
class CreateListProposalBatch:
    """Pure proposal returned by a CREATE_LIST processor before deterministic validation."""

    operations: tuple[ListOperation, ...] = ()
    suggested_title: str | None = None
    suggested_description: str | None = None
    clarifications: tuple[ClarificationQuestion, ...] = ()
    summary: str = ""
    not_implemented: bool = False
    error_code: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class CreateListProcessorOutput:
    """Processor wrapper separating proposal content from authoritative provider telemetry."""

    proposal: CreateListProposalBatch
    provider_metadata: UseCaseProviderMetadata | None = None
