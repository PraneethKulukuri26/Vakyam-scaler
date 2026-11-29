"""Typed context builder isolating minimal data required by CREATE_LIST."""

from dataclasses import dataclass

from voice_engine.domain.lists.entities import ListArtifactState
from voice_engine.domain.processing.clarifications import ClarificationRoundRecord
from voice_engine.use_cases.base import UseCaseInput
from voice_engine.use_cases.create_list.schemas import CreateListConfig


@dataclass(frozen=True)
class CreateListContext:
    """Focused, sanitized context supplied to CREATE_LIST processing."""

    transcript: str
    detected_language: str | None
    user_primary_language: str | None
    user_secondary_languages: tuple[str, ...]
    speaking_style: str | None
    work_domain: str | None
    preferred_output_goal: str | None
    user_frequent_terms: tuple[str, ...]
    workspace_id: str
    workspace_name: str
    workspace_purpose: str | None
    existing_list: ListArtifactState | None
    config: CreateListConfig
    clarification_history: tuple[ClarificationRoundRecord, ...] = ()
    context_hints: tuple[str, ...] = ()


def build_create_list_context(
    request: UseCaseInput[ListArtifactState, CreateListConfig],
) -> CreateListContext:
    """Assemble typed CreateListContext from UseCaseInput without extraneous workspace data."""
    return CreateListContext(
        transcript=request.transcription.transcript,
        detected_language=request.transcription.detected_language,
        user_primary_language=request.user.primary_language,
        user_secondary_languages=request.user.secondary_languages,
        speaking_style=request.user.speaking_style,
        work_domain=request.user.work_domain,
        preferred_output_goal=request.user.preferred_output_goal,
        user_frequent_terms=request.user.frequent_terms,
        workspace_id=request.workspace.workspace_id,
        workspace_name=request.workspace.name,
        workspace_purpose=request.workspace.purpose,
        existing_list=request.existing_artifact,
        config=request.config,
        clarification_history=request.clarification_history,
        context_hints=request.context_hints,
    )
