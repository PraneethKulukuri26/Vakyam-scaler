"""Unit tests for CREATE_LIST use-case contracts, validator, and honest Phase 1 status."""

from decimal import Decimal

import pytest
from voice_engine.application.transcription.dto import TranscriptionResult
from voice_engine.domain.lists.entities import (
    ListArtifactState,
    ListCategory,
    ListItem,
    parse_decimal_quantity,
)
from voice_engine.domain.lists.exceptions import ListDomainError
from voice_engine.domain.lists.operations import (
    AddCategoryOp,
    AddItemOp,
    MoveItemOp,
    RemoveCategoryOp,
    RemoveItemOp,
    RenameCategoryOp,
    RenameListOp,
    UpdateDescriptionOp,
    UpdateItemOp,
)
from voice_engine.domain.processing import (
    ClarificationOption,
    ClarificationQuestion,
    ClarificationReason,
)
from voice_engine.use_cases import (
    UseCaseExecutionStatus,
    UseCaseId,
    UseCaseInput,
    UseCaseProviderMetadata,
    UseCaseUserContext,
    UseCaseWorkspaceContext,
)
from voice_engine.use_cases.create_list import (
    CreateListConfig,
    CreateListProcessorOutput,
    CreateListProposalBatch,
    CreateListUseCaseHandler,
    build_create_list_context,
    validate_proposed_operations,
)
from voice_engine.use_cases.create_list.operations import make_add_item_op

pytestmark = pytest.mark.unit


def _sample_transcription(transcript: str = "ఒక కేజీ క్యారెట్") -> TranscriptionResult:
    return TranscriptionResult(
        transcription_id="tr_test_01",
        session_id=None,
        transcript=transcript,
        detected_language="te-IN",
        language_confidence=0.95,
        segments=None,
        provider_name="sarvam",
        provider_model="saaras:v4",
        provider_latency_ms=100,
        processing_latency_ms=120,
        audio_metadata={"audio_id": "aud_1", "format": "wav", "file_size_bytes": 100},
    )


def _sample_use_case_input(
    *,
    existing_list: ListArtifactState | None = None,
    allow_auto_rename: bool = True,
) -> UseCaseInput[ListArtifactState, CreateListConfig]:
    return UseCaseInput(
        transcription=_sample_transcription(),
        user=UseCaseUserContext(
            user_id="usr_1",
            display_name="Kiran Rao",
            primary_language="te",
            secondary_languages=("en",),
            speaking_style="everyday_codemix",
            work_domain="retail_shop",
        ),
        workspace=UseCaseWorkspaceContext(
            workspace_id="ws_1",
            name="Kalyan Store",
            purpose=None,
        ),
        existing_artifact=existing_list,
        config=CreateListConfig(allow_auto_rename=allow_auto_rename),
    )


@pytest.mark.asyncio
async def test_phase1_create_list_handler_reports_intelligence_not_implemented() -> None:
    handler = CreateListUseCaseHandler()
    result = await handler.process(_sample_use_case_input())

    assert result.use_case_id == UseCaseId.CREATE_LIST
    assert result.status == UseCaseExecutionStatus.NOT_IMPLEMENTED
    assert result.proposed_operations == ()
    assert result.error_code == "INTELLIGENCE_NOT_IMPLEMENTED"


def test_build_create_list_context_carries_minimal_typed_fields() -> None:
    ctx = build_create_list_context(_sample_use_case_input())
    assert ctx.transcript == "ఒక కేజీ క్యారెట్"
    assert ctx.detected_language == "te-IN"
    assert ctx.user_primary_language == "te"
    assert ctx.workspace_name == "Kalyan Store"
    assert ctx.existing_list is None


def test_decimal_quantity_parsing_rejects_float_and_preserves_exact_values() -> None:
    assert parse_decimal_quantity("1.500") == Decimal("1.5")
    assert parse_decimal_quantity(2) == Decimal("2")
    assert parse_decimal_quantity(None) is None

    with pytest.raises(ListDomainError, match="binary float"):
        parse_decimal_quantity(1.5)  # type: ignore[arg-type]
    with pytest.raises(ListDomainError, match="greater than zero"):
        parse_decimal_quantity("0")


def test_validate_proposed_operations_preserves_original_names_and_enforces_rules() -> None:
    op = make_add_item_op(
        name="Tomato",
        original_name="టొమాటో",
        category_name="Vegetables",
        quantity="1.50",
        unit="kg",
    )
    assert isinstance(op, AddItemOp)
    assert op.original_name == "టొమాటో"
    assert op.quantity == Decimal("1.5")

    existing = ListArtifactState(
        list_id="lst_1",
        workspace_id="ws_1",
        title="My Manual Title",
        title_is_manual=True,
        description=None,
        current_revision=1,
        categories=(
            ListCategory(
                id="cat_1",
                list_id="lst_1",
                name="Vegetables",
                normalized_name="vegetables",
                sort_order=0,
                items=(
                    ListItem(
                        id="itm_1",
                        list_id="lst_1",
                        category_id="cat_1",
                        name="Carrot",
                        original_name="క్యారెట్",
                        normalized_name="carrot",
                        description=None,
                        quantity=Decimal("1"),
                        unit="kg",
                        checked=False,
                        sort_order=0,
                        created_at="2026-01-01T00:00:00Z",
                        updated_at="2026-01-01T00:00:00Z",
                    ),
                ),
                created_at="2026-01-01T00:00:00Z",
                updated_at="2026-01-01T00:00:00Z",
            ),
        ),
    )

    # Removing non-empty category without moving/removing its item fails validation.
    with pytest.raises(ListDomainError, match="non-empty category"):
        validate_proposed_operations(
            (RemoveCategoryOp(category_id="cat_1"),),
            existing_list=existing,
        )

    # Moving item away first allows category removal safely.
    validated = validate_proposed_operations(
        (
            MoveItemOp(item_id="itm_1", target_category_name="Root Veg"),
            RemoveCategoryOp(category_id="cat_1"),
            RenameListOp(new_title="Suggested Title", is_manual=False),
        ),
        existing_list=existing,
        allow_auto_rename=False,
    )
    assert len(validated) == 2

    with pytest.raises(ListDomainError, match="does not exist"):
        validate_proposed_operations((RemoveItemOp(item_id="itm_missing"),), existing_list=existing)


def test_validate_create_mode_forbids_update_operations_and_rename_workaround() -> None:
    with pytest.raises(ListDomainError, match="not permitted when creating a new list"):
        validate_proposed_operations(
            (RenameListOp(new_title="Grocery", is_manual=False),),
            existing_list=None,
        )
    with pytest.raises(ListDomainError, match="not permitted when creating a new list"):
        validate_proposed_operations(
            (UpdateDescriptionOp(description="Weekly"),),
            existing_list=None,
        )
    with pytest.raises(ListDomainError, match="not permitted when creating a new list"):
        validate_proposed_operations(
            (RemoveItemOp(item_id="itm_1"),),
            existing_list=None,
        )


def test_validate_intra_batch_conflicts_rejected() -> None:
    existing = ListArtifactState(
        list_id="lst_1",
        workspace_id="ws_1",
        title="Shop",
        title_is_manual=False,
        description=None,
        current_revision=1,
        categories=(
            ListCategory(
                id="cat_1",
                list_id="lst_1",
                name="Vegetables",
                normalized_name="vegetables",
                sort_order=0,
                items=(
                    ListItem(
                        id="itm_1",
                        list_id="lst_1",
                        category_id="cat_1",
                        name="Carrot",
                        original_name="క్యారెట్",
                        normalized_name="carrot",
                        description=None,
                        quantity=Decimal("1"),
                        unit="kg",
                        checked=False,
                        sort_order=0,
                        created_at="2026-01-01T00:00:00Z",
                        updated_at="2026-01-01T00:00:00Z",
                    ),
                ),
                created_at="2026-01-01T00:00:00Z",
                updated_at="2026-01-01T00:00:00Z",
            ),
        ),
    )

    with pytest.raises(ListDomainError, match="remove and update"):
        validate_proposed_operations(
            (RemoveItemOp(item_id="itm_1"), UpdateItemOp(item_id="itm_1", quantity=Decimal("2"))),
            existing_list=existing,
        )

    with pytest.raises(ListDomainError, match="remove and move"):
        validate_proposed_operations(
            (
                MoveItemOp(item_id="itm_1", target_category_name="Other"),
                RemoveItemOp(item_id="itm_1"),
            ),
            existing_list=existing,
        )

    with pytest.raises(ListDomainError, match="Duplicate category creation"):
        validate_proposed_operations(
            (AddCategoryOp(name="Dairy"), AddCategoryOp(name="dairy")),
            existing_list=existing,
        )

    with pytest.raises(ListDomainError, match="adding or moving items into it"):
        validate_proposed_operations(
            (
                RemoveItemOp(item_id="itm_1"),
                RemoveCategoryOp(category_id="cat_1"),
                make_add_item_op(name="Peas", category_name="vegetables"),
            ),
            existing_list=existing,
        )

    with pytest.raises(ListDomainError, match="multiple updates"):
        validate_proposed_operations(
            (
                UpdateItemOp(item_id="itm_1", checked=True),
                UpdateItemOp(item_id="itm_1", quantity=Decimal("3")),
            ),
            existing_list=existing,
        )

    with pytest.raises(ListDomainError, match="rename and remove category"):
        validate_proposed_operations(
            (
                RemoveItemOp(item_id="itm_1"),
                RenameCategoryOp(category_id="cat_1", new_name="Produce"),
                RemoveCategoryOp(category_id="cat_1"),
            ),
            existing_list=existing,
        )


@pytest.mark.asyncio
async def test_handler_supports_create_title_clarification_and_authoritative_telemetry() -> None:
    class _FakeCreateProcessor:
        async def process(self, context: object) -> CreateListProcessorOutput:
            _ = context
            return CreateListProcessorOutput(
                proposal=CreateListProposalBatch(
                    operations=(make_add_item_op(name="Milk", category_name="Dairy"),),
                    suggested_title=None,
                    suggested_description="Weekly essentials",
                    summary="Added Milk",
                ),
                provider_metadata=UseCaseProviderMetadata(
                    provider_name="fake",
                    model="fake-1",
                    latency_ms=25,
                    input_tokens=40,
                    output_tokens=20,
                ),
            )

    handler = CreateListUseCaseHandler(processor=_FakeCreateProcessor())
    res = await handler.process(
        UseCaseInput(
            transcription=_sample_transcription(),
            user=UseCaseUserContext(user_id="usr_1", display_name="Kiran"),
            workspace=UseCaseWorkspaceContext(workspace_id="ws_1", name="Shop"),
            config=CreateListConfig(default_list_title="My Shop List"),
            existing_artifact=None,
        )
    )
    assert res.status == UseCaseExecutionStatus.READY_TO_APPLY
    assert res.suggested_title == "My Shop List"
    assert res.suggested_description == "Weekly essentials"
    assert res.provider_metadata is not None
    assert res.provider_metadata.model == "fake-1"

    class _FakeClarifyProcessor:
        async def process(self, context: object) -> CreateListProposalBatch:
            _ = context
            return CreateListProposalBatch(
                operations=(make_add_item_op(name="Sugar", category_name="Pantry"),),
                clarifications=(
                    ClarificationQuestion(
                        question_id="q_1",
                        reason=ClarificationReason.AMBIGUOUS_UNIT_OR_QUANTITY,
                        prompt="How much sugar?",
                        options=(ClarificationOption(option_id="o1", label="1 kg"),),
                    ),
                ),
            )

    clarify_res = await CreateListUseCaseHandler(processor=_FakeClarifyProcessor()).process(
        _sample_use_case_input()
    )
    assert clarify_res.status == UseCaseExecutionStatus.AWAITING_CLARIFICATION
    assert clarify_res.proposed_operations == ()
    assert len(clarify_res.clarifications) == 1
