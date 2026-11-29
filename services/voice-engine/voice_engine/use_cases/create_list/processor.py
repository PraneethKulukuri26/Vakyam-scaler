"""CREATE_LIST intelligence boundary (Phase 1 structural placeholder; no fake output)."""

from typing import Protocol

from voice_engine.use_cases.create_list.context import CreateListContext
from voice_engine.use_cases.create_list.schemas import (
    CreateListProcessorOutput,
    CreateListProposalBatch,
)


class CreateListProcessor(Protocol):
    """Port for CREATE_LIST interpretation (implemented by fake/LLM intelligence processors)."""

    async def process(
        self,
        context: CreateListContext,
    ) -> CreateListProposalBatch | CreateListProcessorOutput:
        """Analyze CreateListContext and propose typed operations without persisting."""
        ...


class UnconfiguredCreateListProcessor:
    """Honest Phase 1 processor explicitly reporting intelligence is not yet implemented."""

    async def process(self, context: CreateListContext) -> CreateListProposalBatch:
        """Never fabricate items from a transcript; report Phase 3 intelligence status."""
        _ = context.transcript
        return CreateListProposalBatch(
            operations=(),
            summary="List transcript intelligence is scheduled for Phase 3.",
            not_implemented=True,
            error_code="INTELLIGENCE_NOT_IMPLEMENTED",
            error_message=(
                "CREATE_LIST transcript intelligence is not implemented in Phase 1. "
                "No items or operations were fabricated."
            ),
        )
