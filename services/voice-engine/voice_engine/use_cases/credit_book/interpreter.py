"""LLM-backed interpreter for spoken credit-book instructions."""

import json

from voice_engine.application.khata.ports import KhataInterpretRequest, KhataProposal
from voice_engine.use_cases.credit_book.prompts import (
    CREDIT_BOOK_RESPONSE_SCHEMA_STR,
    CREDIT_BOOK_SYSTEM_INSTRUCTION,
    build_payload,
)
from voice_engine.use_cases.llm_exceptions import LLMResponseError
from voice_engine.use_cases.llm_ports import LLMIntegrationServicePort, StructuredLLMRequest

_MAX_OPERATIONS = 20


class LLMKhataInterpreter:
    def __init__(self, *, llm_service: LLMIntegrationServicePort | None) -> None:
        self._llm = llm_service

    @property
    def is_configured(self) -> bool:
        return bool(self._llm is not None and getattr(self._llm, "is_configured", True))

    async def interpret(self, request: KhataInterpretRequest) -> KhataProposal:
        if self._llm is None:
            raise LLMResponseError("Credit book intelligence is not configured.")
        response = await self._llm.invoke_structured(
            StructuredLLMRequest(
                system_prompt=CREDIT_BOOK_SYSTEM_INSTRUCTION,
                user_payload_json=build_payload(
                    transcript=request.transcript,
                    language=request.language,
                    today_iso=request.today_iso,
                    customers=request.customers,
                    recent_entries=request.recent_entries,
                ),
                json_schema_json=CREDIT_BOOK_RESPONSE_SCHEMA_STR,
                schema_name="credit_book_v1",
                max_output_tokens=2048,
            )
        )
        try:
            raw = json.loads(response.raw_json_text)
        except ValueError as exc:
            raise LLMResponseError("Credit book intelligence returned malformed JSON.") from exc
        if not isinstance(raw, dict):
            raise LLMResponseError("Credit book intelligence returned a non-object.")
        outcome = (
            raw.get("outcome") if raw.get("outcome") in {"apply", "clarify", "no_op"} else "no_op"
        )
        return KhataProposal(
            outcome=str(outcome),
            summary=str(raw.get("summary") or "").strip()[:300],
            operations=[op for op in (raw.get("operations") or []) if isinstance(op, dict)][
                :_MAX_OPERATIONS
            ],
            questions=[
                str(q).strip()[:200] for q in (raw.get("questions") or []) if str(q).strip()
            ][:2],
            llm_model=response.model,
            llm_latency_ms=response.latency_ms,
        )
