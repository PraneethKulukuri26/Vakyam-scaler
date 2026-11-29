"""Independent CREATE_LIST use-case handler registered in UseCaseRegistry."""

from voice_engine.domain.lists.entities import (
    ListArtifactState,
    normalize_description,
    normalize_name,
)
from voice_engine.domain.lists.exceptions import ListDomainError
from voice_engine.domain.lists.operations import ListOperation
from voice_engine.use_cases.base import (
    UseCaseDescriptor,
    UseCaseExecutionStatus,
    UseCaseId,
    UseCaseInput,
    UseCaseResult,
)
from voice_engine.use_cases.create_list.context import build_create_list_context
from voice_engine.use_cases.create_list.processor import (
    CreateListProcessor,
    UnconfiguredCreateListProcessor,
)
from voice_engine.use_cases.create_list.schemas import (
    CreateListConfig,
    CreateListProcessorOutput,
)
from voice_engine.use_cases.create_list.validator import (
    sanitize_voice_operations,
    validate_proposed_operations,
)


class CreateListUseCaseHandler:
    """Layer 2 handler for CREATE_LIST; decoupled from SQLite and Layer 1 STT."""

    def __init__(self, processor: CreateListProcessor | None = None) -> None:
        self._processor: CreateListProcessor = processor or UnconfiguredCreateListProcessor()
        self._descriptor = UseCaseDescriptor(
            id=UseCaseId.CREATE_LIST,
            name="Create a List",
            description=(
                "Turn natural spoken items into a structured, categorized list with "
                "quantities, units, and incremental voice updates."
            ),
            enabled=True,
            supports_incremental_updates=True,
            intelligence_ready=not isinstance(self._processor, UnconfiguredCreateListProcessor),
        )

    @property
    def descriptor(self) -> UseCaseDescriptor:
        """Return public use-case descriptor."""
        return self._descriptor

    async def process(
        self,
        request: UseCaseInput[ListArtifactState, CreateListConfig],
    ) -> UseCaseResult[ListOperation]:
        """Build typed context, invoke processor, validate operations, and return result."""
        context = build_create_list_context(request)
        raw_output = await self._processor.process(context)
        if isinstance(raw_output, CreateListProcessorOutput):
            proposal = raw_output.proposal
            provider_meta = raw_output.provider_metadata
        else:
            proposal = raw_output
            provider_meta = None

        if proposal.not_implemented:
            return UseCaseResult(
                use_case_id=UseCaseId.CREATE_LIST,
                status=UseCaseExecutionStatus.NOT_IMPLEMENTED,
                proposed_operations=(),
                summary=proposal.summary,
                provider_metadata=provider_meta,
                error_code=proposal.error_code or "INTELLIGENCE_NOT_IMPLEMENTED",
                error_message=proposal.error_message,
            )

        if proposal.error_code:
            return UseCaseResult(
                use_case_id=UseCaseId.CREATE_LIST,
                status=UseCaseExecutionStatus.FAILED,
                proposed_operations=(),
                summary=proposal.summary,
                provider_metadata=provider_meta,
                error_code=proposal.error_code,
                error_message=proposal.error_message,
            )

        if proposal.clarifications:
            return UseCaseResult(
                use_case_id=UseCaseId.CREATE_LIST,
                status=UseCaseExecutionStatus.AWAITING_CLARIFICATION,
                proposed_operations=(),
                summary=proposal.summary or "Clarification required before applying changes.",
                clarifications=proposal.clarifications,
                provider_metadata=provider_meta,
            )

        try:
            effective_ops = sanitize_voice_operations(
                proposal.operations,
                existing_list=context.existing_list,
            )
            validated_ops = validate_proposed_operations(
                effective_ops,
                existing_list=context.existing_list,
                allow_auto_rename=context.config.allow_auto_rename,
            )
            suggested_title: str | None = None
            suggested_description: str | None = None
            if context.existing_list is None:
                if proposal.suggested_title and proposal.suggested_title.strip():
                    suggested_title = normalize_name(
                        proposal.suggested_title,
                        field_label="Suggested list title",
                        max_length=120,
                    )
                else:
                    suggested_title = context.config.default_list_title
                suggested_description = normalize_description(proposal.suggested_description)
            elif proposal.suggested_title is not None or proposal.suggested_description is not None:
                raise ListDomainError(
                    "suggested_title and suggested_description are only valid when creating a list."
                )
        except ListDomainError as exc:
            return UseCaseResult(
                use_case_id=UseCaseId.CREATE_LIST,
                status=UseCaseExecutionStatus.FAILED,
                proposed_operations=(),
                summary="Proposed operations failed structural validation.",
                provider_metadata=provider_meta,
                error_code=exc.error_code,
                error_message=exc.message,
            )

        if not validated_ops:
            # When every proposed op was redundant, the LLM summary would claim changes that
            # never happen; report the honest outcome instead.
            no_op_summary = (
                "No effective list changes were found in the proposed operations."
                if proposal.operations
                else proposal.summary or "No list changes proposed."
            )
            return UseCaseResult(
                use_case_id=UseCaseId.CREATE_LIST,
                status=UseCaseExecutionStatus.NO_OP,
                proposed_operations=(),
                summary=no_op_summary,
                provider_metadata=provider_meta,
            )

        return UseCaseResult(
            use_case_id=UseCaseId.CREATE_LIST,
            status=UseCaseExecutionStatus.READY_TO_APPLY,
            proposed_operations=validated_ops,
            summary=proposal.summary or f"Validated {len(validated_ops)} list operation(s).",
            suggested_title=suggested_title,
            suggested_description=suggested_description,
            provider_metadata=provider_meta,
        )
