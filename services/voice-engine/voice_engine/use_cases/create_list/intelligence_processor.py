"""Production CREATE_LIST processor using the provider-independent LLM client port."""

import json
from typing import Any

from voice_engine.domain.lists.entities import ListArtifactState, parse_decimal_quantity
from voice_engine.domain.lists.exceptions import ListDomainError
from voice_engine.domain.lists.operations import (
    AddCategoryOp,
    ListOperation,
    ListOperationType,
    MoveItemOp,
    RemoveCategoryOp,
    RemoveItemOp,
    RenameCategoryOp,
    RenameListOp,
    UpdateDescriptionOp,
    UpdateItemOp,
)
from voice_engine.domain.processing.clarifications import (
    ClarificationOption,
    ClarificationQuestion,
    ClarificationReason,
)
from voice_engine.domain.processing.exceptions import ClarificationValidationError
from voice_engine.use_cases.base import UseCaseProviderMetadata
from voice_engine.use_cases.create_list.context import CreateListContext
from voice_engine.use_cases.create_list.operations import make_add_item_op
from voice_engine.use_cases.create_list.prompts import (
    CREATE_LIST_RESPONSE_JSON_SCHEMA_STR,
    CREATE_LIST_SYSTEM_INSTRUCTION,
    build_create_list_user_payload_json,
)
from voice_engine.use_cases.create_list.schemas import (
    CreateListProcessorOutput,
    CreateListProposalBatch,
)
from voice_engine.use_cases.llm_ports import (
    LLMIntegrationServicePort,
    StructuredLLMRequest,
)

_CREATE_LIST_MAX_OUTPUT_TOKENS = 4096


def _opt_str(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, str):
        cleaned = val.strip()
        return cleaned if cleaned else None
    raise ListDomainError("Expected string or null field in LLM operation payload.")


def _req_str(raw: dict[str, Any], key: str) -> str:
    val = raw.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ListDomainError(f"LLM proposal operation requires non-empty '{key}'.")
    return val.strip()


def _parse_operation(raw: dict[str, Any], *, default_category: str) -> ListOperation:
    op_type_raw = raw.get("op_type")
    if not isinstance(op_type_raw, str):
        raise ListDomainError("LLM operation missing valid string 'op_type'.")
    try:
        op_type = ListOperationType(op_type_raw)
    except ValueError as exc:
        raise ListDomainError(f"Unsupported operation type '{op_type_raw}' from LLM.") from exc

    if op_type == ListOperationType.ADD_ITEM:
        name = _req_str(raw, "name")
        original = _opt_str(raw.get("original_name")) or name
        category = _opt_str(raw.get("category_name")) or default_category
        raw_qty = raw.get("quantity")
        qty = (
            parse_decimal_quantity(str(raw_qty))
            if raw_qty is not None and str(raw_qty).strip() != ""
            else None
        )
        return make_add_item_op(
            name=name,
            original_name=original,
            category_name=category,
            quantity=qty,
            unit=_opt_str(raw.get("unit")),
            description=_opt_str(raw.get("description")),
            checked=bool(raw.get("checked", False)),
        )

    if op_type == ListOperationType.UPDATE_ITEM:
        raw_qty = raw.get("quantity")
        qty = (
            parse_decimal_quantity(str(raw_qty))
            if raw_qty is not None and str(raw_qty).strip() != ""
            else None
        )
        raw_checked = raw.get("checked")
        if raw_checked is not None and not isinstance(raw_checked, bool):
            raise ListDomainError("UpdateItemOp 'checked' must be boolean or null.")
        return UpdateItemOp(
            item_id=_req_str(raw, "item_id"),
            name=_opt_str(raw.get("name")),
            original_name=_opt_str(raw.get("original_name")),
            description=_opt_str(raw.get("description")),
            quantity=qty,
            clear_quantity=bool(raw.get("clear_quantity", False)),
            unit=_opt_str(raw.get("unit")),
            clear_unit=bool(raw.get("clear_unit", False)),
            checked=raw_checked,
        )

    if op_type == ListOperationType.REMOVE_ITEM:
        return RemoveItemOp(item_id=_req_str(raw, "item_id"))

    if op_type == ListOperationType.MOVE_ITEM:
        return MoveItemOp(
            item_id=_req_str(raw, "item_id"),
            target_category_name=_req_str(raw, "target_category_name"),
        )

    if op_type == ListOperationType.ADD_CATEGORY:
        # Models frequently place the category under `category_name`; accept either field.
        category = _opt_str(raw.get("name")) or _opt_str(raw.get("category_name"))
        if category is None:
            raise ListDomainError("LLM add_category operation requires a category name.")
        return AddCategoryOp(name=category)

    if op_type == ListOperationType.RENAME_CATEGORY:
        return RenameCategoryOp(
            category_id=_req_str(raw, "category_id"),
            new_name=_req_str(raw, "new_name"),
        )

    if op_type == ListOperationType.REMOVE_CATEGORY:
        return RemoveCategoryOp(category_id=_req_str(raw, "category_id"))

    if op_type == ListOperationType.RENAME_LIST:
        return RenameListOp(
            new_title=_req_str(raw, "new_title"),
            is_manual=False,  # Server-enforced: voice renames are never marked manual
        )

    return UpdateDescriptionOp(description=_opt_str(raw.get("description")))


def _parse_clarifications(
    raw_items: Any,
    *,
    existing_list: ListArtifactState | None,
) -> tuple[ClarificationQuestion, ...]:
    if not isinstance(raw_items, list):
        raise ClarificationValidationError("LLM 'clarifications' field must be an array.")

    valid_item_ids: set[str] = set()
    valid_cat_ids: set[str] = set()
    if existing_list is not None:
        for cat in existing_list.categories:
            valid_cat_ids.add(cat.id)
            valid_item_ids.update(item.id for item in cat.items)

    questions: list[ClarificationQuestion] = []
    seen_q_ids: set[str] = set()
    for raw_q in raw_items:
        if not isinstance(raw_q, dict):
            raise ClarificationValidationError("Clarification question entry must be an object.")
        qid = _req_str(raw_q, "question_id")
        if qid in seen_q_ids:
            raise ClarificationValidationError(f"Duplicate clarification question_id '{qid}'.")
        seen_q_ids.add(qid)
        reason_raw = raw_q.get("reason")
        if not isinstance(reason_raw, str):
            raise ClarificationValidationError("Clarification question missing valid 'reason'.")
        reason = ClarificationReason(reason_raw)
        prompt = _req_str(raw_q, "prompt")
        raw_opts = raw_q.get("options", [])
        if not isinstance(raw_opts, list):
            raise ClarificationValidationError("Clarification options must be an array.")
        opts: list[ClarificationOption] = []
        for raw_opt in raw_opts:
            if not isinstance(raw_opt, dict):
                raise ClarificationValidationError("Clarification option must be an object.")
            t_item = _opt_str(raw_opt.get("target_item_id"))
            t_cat = _opt_str(raw_opt.get("target_category_id"))
            if t_item is not None and t_item not in valid_item_ids:
                raise ListDomainError(
                    f"LLM clarification referenced non-existent item_id '{t_item}'."
                )
            if t_cat is not None and t_cat not in valid_cat_ids:
                raise ListDomainError(
                    f"LLM clarification referenced non-existent category_id '{t_cat}'."
                )
            opts.append(
                ClarificationOption(
                    option_id=_req_str(raw_opt, "option_id"),
                    label=_req_str(raw_opt, "label"),
                    description=_opt_str(raw_opt.get("description")),
                    target_item_id=t_item,
                    target_category_id=t_cat,
                )
            )
        questions.append(
            ClarificationQuestion(
                question_id=qid,
                reason=reason,
                prompt=prompt,
                target_phrase=_opt_str(raw_q.get("target_phrase")),
                allow_custom_answer=bool(raw_q.get("allow_custom_answer", True)),
                options=tuple(opts),
            )
        )
    return tuple(questions)


class IntelligenceCreateListProcessor:
    """CreateListProcessor delegating intelligence strictly to LLMIntegrationServicePort."""

    def __init__(self, *, llm_service: LLMIntegrationServicePort) -> None:
        self._llm_service = llm_service

    async def process(self, context: CreateListContext) -> CreateListProcessorOutput:
        """Build untrusted JSON context, invoke LLM integration service, & map typed proposals."""
        user_payload = build_create_list_user_payload_json(context)
        llm_request = StructuredLLMRequest(
            system_prompt=CREATE_LIST_SYSTEM_INSTRUCTION,
            user_payload_json=user_payload,
            json_schema_json=CREATE_LIST_RESPONSE_JSON_SCHEMA_STR,
            schema_name="create_list_proposal_v1",
            # Indic scripts tokenize densely; 2048 truncated realistic Telugu proposals.
            max_output_tokens=_CREATE_LIST_MAX_OUTPUT_TOKENS,
        )
        llm_response = await self._llm_service.invoke_structured(llm_request)
        provider_meta = UseCaseProviderMetadata(
            provider_name=llm_response.provider_name,
            model=llm_response.model,
            latency_ms=llm_response.latency_ms,
            input_tokens=llm_response.input_tokens,
            output_tokens=llm_response.output_tokens,
            total_tokens=llm_response.total_tokens,
            request_id=llm_response.request_id,
        )

        try:
            payload = json.loads(llm_response.raw_json_text)
        except ValueError:
            return CreateListProcessorOutput(
                proposal=CreateListProposalBatch(
                    summary="LLM returned malformed JSON.",
                    error_code="PROVIDER_RESPONSE_ERROR",
                    error_message="Structured intelligence output could not be parsed as JSON.",
                ),
                provider_metadata=provider_meta,
            )

        if not isinstance(payload, dict):
            return CreateListProcessorOutput(
                proposal=CreateListProposalBatch(
                    summary="LLM returned non-object payload.",
                    error_code="PROVIDER_RESPONSE_ERROR",
                    error_message="Structured intelligence output root must be an object.",
                ),
                provider_metadata=provider_meta,
            )

        outcome = payload.get("outcome")
        if outcome not in {"apply", "clarify", "no_op"}:
            return CreateListProcessorOutput(
                proposal=CreateListProposalBatch(
                    summary="LLM returned invalid outcome.",
                    error_code="PROVIDER_RESPONSE_ERROR",
                    error_message="Structured intelligence output contained an unknown outcome.",
                ),
                provider_metadata=provider_meta,
            )

        summary = _opt_str(payload.get("summary")) or ""
        try:
            if outcome == "clarify":
                clarifications = _parse_clarifications(
                    payload.get("clarifications"),
                    existing_list=context.existing_list,
                )
                if not clarifications:
                    raise ClarificationValidationError(
                        "LLM selected 'clarify' outcome without supplying clarification questions."
                    )
                return CreateListProcessorOutput(
                    proposal=CreateListProposalBatch(
                        operations=(),
                        clarifications=clarifications,
                        summary=summary or "Clarification required before applying changes.",
                    ),
                    provider_metadata=provider_meta,
                )

            if outcome == "no_op":
                return CreateListProcessorOutput(
                    proposal=CreateListProposalBatch(
                        operations=(),
                        summary=summary or "No list changes proposed.",
                    ),
                    provider_metadata=provider_meta,
                )

            raw_ops = payload.get("operations", [])
            if not isinstance(raw_ops, list):
                raise ListDomainError("LLM 'operations' field must be an array.")
            ops = tuple(
                _parse_operation(op_raw, default_category=context.config.default_category_name)
                for op_raw in raw_ops
                if isinstance(op_raw, dict)
            )
            if len(ops) != len(raw_ops):
                raise ListDomainError("Every item in LLM 'operations' must be an object.")

            return CreateListProcessorOutput(
                proposal=CreateListProposalBatch(
                    operations=ops,
                    suggested_title=_opt_str(payload.get("suggested_title")),
                    suggested_description=_opt_str(payload.get("suggested_description")),
                    summary=summary,
                ),
                provider_metadata=provider_meta,
            )
        except (ListDomainError, ClarificationValidationError, ValueError) as exc:
            err_code = getattr(exc, "error_code", "LIST_VALIDATION_ERROR")
            err_msg = getattr(exc, "message", str(exc))
            return CreateListProcessorOutput(
                proposal=CreateListProposalBatch(
                    operations=(),
                    summary="LLM proposal failed deterministic structural validation.",
                    error_code=str(err_code),
                    error_message=str(err_msg),
                ),
                provider_metadata=provider_meta,
            )
