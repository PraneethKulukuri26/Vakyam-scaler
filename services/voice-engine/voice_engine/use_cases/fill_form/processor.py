"""Gemini-backed FormFiller using the provider-independent LLM integration service."""

import json
from typing import Any

from voice_engine.application.forms.ports import FormFillProposal, FormFillRequest
from voice_engine.use_cases.fill_form.prompts import (
    FILL_FORM_RESPONSE_SCHEMA_STR,
    FILL_FORM_SYSTEM_INSTRUCTION,
    build_fill_form_payload,
)
from voice_engine.use_cases.llm_exceptions import LLMResponseError
from voice_engine.use_cases.llm_ports import LLMIntegrationServicePort, StructuredLLMRequest

_MAX_OPERATIONS = 150
_MAX_OUTPUT_TOKENS = 6144


class LLMFormFiller:
    def __init__(self, *, llm_service: LLMIntegrationServicePort | None) -> None:
        self._llm = llm_service

    @property
    def is_configured(self) -> bool:
        return bool(self._llm is not None and getattr(self._llm, "is_configured", True))

    async def propose(self, request: FormFillRequest) -> FormFillProposal:
        if self._llm is None:
            raise LLMResponseError("Form intelligence is not configured.")
        payload = build_fill_form_payload(
            form=request.template_catalog,
            current_state=request.current_state,
            transcript=request.transcript,
            language=request.language,
            today_iso=request.today_iso,
            answering_question=request.answering_question,
        )
        response = await self._llm.invoke_structured(
            StructuredLLMRequest(
                system_prompt=FILL_FORM_SYSTEM_INSTRUCTION,
                user_payload_json=payload,
                json_schema_json=FILL_FORM_RESPONSE_SCHEMA_STR,
                schema_name="fill_form_proposal_v1",
                max_output_tokens=_MAX_OUTPUT_TOKENS,
            )
        )
        try:
            raw = json.loads(response.raw_json_text)
        except ValueError as exc:
            raise LLMResponseError("Form intelligence returned malformed JSON.") from exc
        if not isinstance(raw, dict):
            raise LLMResponseError("Form intelligence returned a non-object.")
        return parse_proposal(raw, llm_model=response.model, latency_ms=response.latency_ms)


def parse_proposal(
    raw: dict[str, Any], *, llm_model: str | None, latency_ms: int | None
) -> FormFillProposal:
    outcome = raw.get("outcome")
    if outcome not in {"apply", "clarify", "no_op"}:
        outcome = "no_op"
    operations = [op for op in (raw.get("operations") or []) if isinstance(op, dict)][
        :_MAX_OPERATIONS
    ]
    questions = [
        {
            "prompt": str(q.get("prompt", "")).strip(),
            "options": [str(o) for o in (q.get("options") or []) if str(o).strip()][:6],
            "paths": [str(p) for p in (q.get("paths") or [])][:6],
        }
        for q in (raw.get("questions") or [])
        if isinstance(q, dict) and str(q.get("prompt", "")).strip()
    ][:2]
    return FormFillProposal(
        outcome=str(outcome),
        summary=str(raw.get("summary") or "").strip()[:300],
        operations=operations,
        questions=questions,
        llm_model=llm_model,
        llm_latency_ms=latency_ms,
    )
