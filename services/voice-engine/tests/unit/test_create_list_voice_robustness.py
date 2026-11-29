"""Regression tests for CREATE_LIST against real malformed Gemini proposals.

Each fake LLM payload below mirrors output captured from gemini-3.1-flash-lite on Telugu
transcripts, which previously failed or silently mis-applied list changes.
"""

import json
from decimal import Decimal
from typing import Any

import pytest
from voice_engine.application.transcription.dto import TranscriptionResult
from voice_engine.domain.lists.entities import ListArtifactState, ListCategory, ListItem
from voice_engine.domain.lists.exceptions import ListDomainError
from voice_engine.domain.lists.operations import (
    AddCategoryOp,
    AddItemOp,
    RemoveItemOp,
    UpdateItemOp,
)
from voice_engine.use_cases import (
    UseCaseExecutionStatus,
    UseCaseInput,
    UseCaseUserContext,
    UseCaseWorkspaceContext,
)
from voice_engine.use_cases.create_list import (
    CreateListConfig,
    CreateListUseCaseHandler,
    IntelligenceCreateListProcessor,
    validate_proposed_operations,
)
from voice_engine.use_cases.create_list.operations import make_add_item_op
from voice_engine.use_cases.create_list.prompts import (
    CREATE_LIST_RESPONSE_JSON_SCHEMA,
    CREATE_LIST_SYSTEM_INSTRUCTION,
)
from voice_engine.use_cases.create_list.validator import sanitize_voice_operations
from voice_engine.use_cases.llm_ports import StructuredLLMRequest, StructuredLLMResponse

pytestmark = pytest.mark.unit

_TS = "2026-01-01T00:00:00Z"
_KANDI_ID = "itm_kandi"
_MINAPA_ID = "itm_minapa"


class _FakeLLMService:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload
        self.requests: list[StructuredLLMRequest] = []

    async def invoke_structured(self, request: StructuredLLMRequest) -> StructuredLLMResponse:
        self.requests.append(request)
        return StructuredLLMResponse(
            raw_json_text=json.dumps(self._payload, ensure_ascii=False),
            provider_name="gemini",
            model="gemini-3.1-flash-lite",
            latency_ms=10,
        )


def _item(item_id: str, name: str) -> ListItem:
    return ListItem(
        id=item_id,
        list_id="lst_1",
        category_id="cat_general",
        name=name,
        original_name=name,
        normalized_name=name,
        description=None,
        quantity=Decimal("1"),
        unit="kg",
        checked=False,
        sort_order=0,
        created_at=_TS,
        updated_at=_TS,
    )


def _existing_list() -> ListArtifactState:
    return ListArtifactState(
        list_id="lst_1",
        workspace_id="ws_1",
        title="కిరాణా",
        title_is_manual=False,
        description=None,
        current_revision=1,
        categories=(
            ListCategory(
                id="cat_general",
                list_id="lst_1",
                name="General",
                normalized_name="general",
                sort_order=0,
                items=(_item(_KANDI_ID, "కందిపప్పు"), _item(_MINAPA_ID, "మినపప్పు")),
                created_at=_TS,
                updated_at=_TS,
            ),
        ),
    )


def _input(
    transcript: str, existing: ListArtifactState | None = None
) -> UseCaseInput[ListArtifactState, CreateListConfig]:
    return UseCaseInput(
        transcription=TranscriptionResult(
            transcription_id="tr_1",
            session_id=None,
            transcript=transcript,
            detected_language="te-IN",
            language_confidence=None,
            segments=None,
            provider_name="sarvam",
            provider_model="saaras:v4",
            provider_latency_ms=1,
            processing_latency_ms=1,
            audio_metadata={},
        ),
        user=UseCaseUserContext(user_id="usr_1", display_name="Test", primary_language="te"),
        workspace=UseCaseWorkspaceContext(workspace_id="ws_1", name="Kirana"),
        config=CreateListConfig(),
        existing_artifact=existing,
    )


def _handler(payload: dict[str, Any]) -> tuple[CreateListUseCaseHandler, _FakeLLMService]:
    fake = _FakeLLMService(payload)
    processor = IntelligenceCreateListProcessor(llm_service=fake)
    return CreateListUseCaseHandler(processor=processor), fake


def _add_item(name: str) -> dict[str, Any]:
    return {
        "op_type": "add_item",
        "name": name,
        "original_name": name,
        "category_name": "General",
        "quantity": "1",
        "unit": "kg",
    }


@pytest.mark.asyncio
async def test_add_category_under_category_name_field_no_longer_fails_telugu_create() -> None:
    """Captured: `ఒక కేజీ మినపప్పు, ఒక కేజీ కందిపప్పు` failed 'requires non-empty name'."""
    handler, fake = _handler(
        {
            "outcome": "apply",
            "summary": "Added two dals.",
            "suggested_title": "కిరాణా సామాగ్రి",
            "operations": [
                {"op_type": "add_category", "category_name": "General"},
                _add_item("మినపప్పు"),
                _add_item("కందిపప్పు"),
            ],
            "clarifications": [],
        }
    )

    result = await handler.process(_input("ఒక కేజీ మినపప్పు, ఒక కేజీ కందిపప్పు"))

    assert result.status == UseCaseExecutionStatus.READY_TO_APPLY
    assert result.suggested_title == "కిరాణా సామాగ్రి"
    items = [op for op in result.proposed_operations if isinstance(op, AddItemOp)]
    assert [(op.name, op.quantity, op.unit) for op in items] == [
        ("మినపప్పు", Decimal("1"), "kg"),
        ("కందిపప్పు", Decimal("1"), "kg"),
    ]
    assert fake.requests[0].max_output_tokens >= 4096


@pytest.mark.asyncio
async def test_repeated_empty_update_items_become_honest_no_op() -> None:
    """Captured: update_item with only item_id plus foreign fields, repeated many times."""
    junk_update = {
        "op_type": "update_item",
        "item_id": _KANDI_ID,
        "new_name": None,
        "new_title": None,
        "is_manual": None,
    }
    handler, _ = _handler(
        {
            "outcome": "apply",
            "summary": "Updated the quantity of కందిపప్పు to 2 kg.",
            "operations": [junk_update] * 25,
            "clarifications": [],
        }
    )

    result = await handler.process(_input("ఇంకో కేజీ కందిపప్పు", _existing_list()))

    assert result.status == UseCaseExecutionStatus.NO_OP
    assert result.proposed_operations == ()
    assert "2 kg" not in result.summary


@pytest.mark.asyncio
async def test_effective_update_survives_alongside_redundant_ops() -> None:
    handler, _ = _handler(
        {
            "outcome": "apply",
            "summary": "Set కందిపప్పు to 2 kg and added sugar.",
            "operations": [
                {"op_type": "update_item", "item_id": _KANDI_ID, "quantity": "2", "unit": "kg"},
                {"op_type": "update_item", "item_id": _KANDI_ID, "quantity": "2", "unit": "kg"},
                {"op_type": "add_category", "name": "general"},
                _add_item("చక్కెర"),
            ],
            "clarifications": [],
        }
    )

    result = await handler.process(_input("కందిపప్పు రెండు కేజీలు చెయ్యి, ఒక కేజీ చక్కెర", _existing_list()))

    assert result.status == UseCaseExecutionStatus.READY_TO_APPLY
    ops = result.proposed_operations
    assert len(ops) == 2
    assert isinstance(ops[0], UpdateItemOp) and ops[0].quantity == Decimal("2")
    assert isinstance(ops[1], AddItemOp) and ops[1].name == "చక్కెర"


def test_sanitize_drops_add_category_created_earlier_in_batch() -> None:
    ops = (
        make_add_item_op(name="Rice", category_name="Grains"),
        AddCategoryOp(name="grains"),
        AddCategoryOp(name="Dairy"),
        AddCategoryOp(name="dairy"),
    )

    cleaned = sanitize_voice_operations(ops, existing_list=None)

    assert [type(op) for op in cleaned] == [AddItemOp, AddCategoryOp]
    assert isinstance(cleaned[1], AddCategoryOp) and cleaned[1].name == "Dairy"


def test_sanitize_drops_update_matching_current_values_but_keeps_real_changes() -> None:
    existing = _existing_list()
    ops = (
        UpdateItemOp(item_id=_KANDI_ID, quantity=Decimal("1"), unit="kg"),
        UpdateItemOp(item_id=_MINAPA_ID, checked=True),
        RemoveItemOp(item_id=_KANDI_ID),
    )

    cleaned = sanitize_voice_operations(ops, existing_list=existing)

    assert cleaned == (UpdateItemOp(item_id=_MINAPA_ID, checked=True), RemoveItemOp(_KANDI_ID))


def test_manual_validation_still_rejects_duplicate_category_creation() -> None:
    with pytest.raises(ListDomainError, match="Duplicate category creation"):
        validate_proposed_operations(
            (AddCategoryOp(name="Dairy"), AddCategoryOp(name="dairy")),
            existing_list=None,
        )


def test_prompt_documents_fields_per_operation() -> None:
    assert "OPERATION FIELD RULES" in CREATE_LIST_SYSTEM_INSTRUCTION
    assert "NEVER repeat an identical operation" in CREATE_LIST_SYSTEM_INSTRUCTION
    assert "use `update_item` on its `item_id` instead of `add_item`" in (
        CREATE_LIST_SYSTEM_INSTRUCTION
    )


def test_operation_schema_emits_target_ids_before_value_fields() -> None:
    """Constrained decoding follows key order; item_id after quantity caused update loops."""
    op_schema = CREATE_LIST_RESPONSE_JSON_SCHEMA["properties"]["operations"]["items"]
    for order in (list(op_schema["properties"]), op_schema["propertyOrdering"]):
        assert order[:3] == ["op_type", "item_id", "category_id"]
        assert order.index("item_id") < order.index("quantity")
    assert set(op_schema["propertyOrdering"]) == set(op_schema["properties"])


def test_prompt_requires_meaningful_categories_in_speaker_language() -> None:
    assert "CATEGORY RULES" in CREATE_LIST_SYSTEM_INSTRUCTION
    assert "every `add_item` MUST get a meaningful `category_name`" in (
        CREATE_LIST_SYSTEM_INSTRUCTION
    )
    assert "user_preferences.primary_language" in CREATE_LIST_SYSTEM_INSTRUCTION
    assert "Never create a near-duplicate category" in CREATE_LIST_SYSTEM_INSTRUCTION


def test_prompt_requires_follow_up_questions_for_vague_speech() -> None:
    prompt = CREATE_LIST_SYSTEM_INSTRUCTION
    assert "ALWAYS ask" in prompt
    assert "An amount or unit with no item" in prompt
    assert "NEVER add an unrecognizable word as an item name" in prompt
    assert "do NOT change it; ask whether to change" in prompt
    assert "Do NOT ask when an item is specific but has no amount" in prompt


def test_prompt_maps_bought_phrases_to_ticks_without_changing_amounts() -> None:
    prompt = CREATE_LIST_SYSTEM_INSTRUCTION
    assert "BOUGHT / TICK-OFF RULES" in prompt
    assert "`checked`=true for each matching item. Do NOT change quantity" in prompt
    assert "`checked`=false" in prompt


@pytest.mark.asyncio
async def test_bought_phrase_ticks_item_and_keeps_quantity() -> None:
    handler, _ = _handler(
        {
            "outcome": "apply",
            "summary": "Marked dal as bought.",
            "operations": [{"op_type": "update_item", "item_id": _KANDI_ID, "checked": True}],
            "clarifications": [],
        }
    )
    result = await handler.process(_input("కందిపప్పు తీసుకున్నా", _existing_list()))
    assert result.status == UseCaseExecutionStatus.READY_TO_APPLY
    (op,) = result.proposed_operations
    assert isinstance(op, UpdateItemOp)
    assert op.checked is True and op.quantity is None
