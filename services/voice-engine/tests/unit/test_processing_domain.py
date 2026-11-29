"""Unit tests for Stage 3A pure processing domain contracts and CreateList extensions."""

import pytest
from voice_engine.domain.processing import (
    ClarificationAnswer,
    ClarificationOption,
    ClarificationQuestion,
    ClarificationReason,
    ClarificationRoundRecord,
    ClarificationValidationError,
    ProcessingDomainError,
    ProcessingRun,
    ProcessingRunStatus,
    ProcessingStateConflictError,
    deserialize_clarification_history,
    deserialize_clarification_questions,
    serialize_clarification_history,
    serialize_clarification_questions,
    validate_clarification_answers,
    validate_processing_transition,
)
from voice_engine.use_cases.llm_ports import (
    LLMProviderCapabilities,
    StructuredLLMClient,
    StructuredLLMRequest,
    StructuredLLMResponse,
)

pytestmark = pytest.mark.unit


def test_processing_domain_error_does_not_inherit_core_errors() -> None:
    from voice_engine.core.errors import ScalarBaseError

    err = ProcessingDomainError("Pure domain failure", error_code="TEST_CODE")
    assert isinstance(err, Exception)
    assert not isinstance(err, ScalarBaseError)


def test_processing_run_lifecycle_transitions_and_terminal_guards() -> None:
    validate_processing_transition(
        ProcessingRunStatus.RUNNING, ProcessingRunStatus.AWAITING_CLARIFICATION
    )
    validate_processing_transition(ProcessingRunStatus.RUNNING, ProcessingRunStatus.APPLIED)
    validate_processing_transition(
        ProcessingRunStatus.AWAITING_CLARIFICATION, ProcessingRunStatus.EXPIRED
    )
    validate_processing_transition(
        ProcessingRunStatus.AWAITING_CLARIFICATION, ProcessingRunStatus.STALE
    )

    for terminal in (
        ProcessingRunStatus.APPLIED,
        ProcessingRunStatus.NO_OP,
        ProcessingRunStatus.FAILED,
        ProcessingRunStatus.NOT_IMPLEMENTED,
        ProcessingRunStatus.CANCELLED,
        ProcessingRunStatus.STALE,
        ProcessingRunStatus.EXPIRED,
    ):
        with pytest.raises(ProcessingStateConflictError):
            validate_processing_transition(terminal, ProcessingRunStatus.RUNNING)


def test_processing_run_entity_invariants_for_completion_and_expiry() -> None:
    common = dict(
        id="run_1",
        user_id="usr_1",
        workspace_id="ws_1",
        use_case_id="CREATE_LIST",
        retry_of_run_id=None,
        pinned_recording_id="rec_1",
        pinned_transcription_attempt_id="rta_1",
        pinned_attempt_number=1,
        pinned_recording_name="note.wav",
        pinned_transcript="2 kg rice",
        pinned_detected_language="en",
        pinned_target_list_id=None,
        pinned_applied_list_id=None,
        pinned_applied_list_title=None,
        recording_id="rec_1",
        transcription_attempt_id="rta_1",
        target_list_id=None,
        applied_list_id=None,
        base_revision=None,
        applied_revision=None,
        worker_instance_id="wrk_1",
        execution_token=1,
        idempotency_key="idem_1",
        request_fingerprint="fp_1",
        proposed_title=None,
        proposed_description=None,
        proposed_operations=(),
        summary="",
        clarification_round=0,
        pending_clarifications=(),
        clarification_history=(),
        llm_provider=None,
        llm_model=None,
        input_tokens=None,
        output_tokens=None,
        llm_latency_ms=None,
        error_code=None,
        error_message=None,
        recording_deleted_at=None,
        list_deleted_at=None,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )
    run = ProcessingRun(
        **common,
        status=ProcessingRunStatus.AWAITING_CLARIFICATION,
        clarification_expires_at="2026-01-08T00:00:00Z",
        completed_at=None,
    )
    assert run.execution_token == 1

    with pytest.raises(ProcessingDomainError, match="clarification_expires_at"):
        ProcessingRun(
            **common,
            status=ProcessingRunStatus.AWAITING_CLARIFICATION,
            clarification_expires_at=None,
            completed_at=None,
        )

    with pytest.raises(ProcessingDomainError, match="completed_at"):
        ProcessingRun(
            **common,
            status=ProcessingRunStatus.EXPIRED,
            clarification_expires_at=None,
            completed_at=None,
        )


def test_clarification_validation_and_roundtrip_serialization() -> None:
    q1 = ClarificationQuestion(
        question_id="q_1",
        reason=ClarificationReason.DUPLICATE_CANDIDATE,
        prompt="Which rice item should be updated?",
        target_phrase="rice",
        allow_custom_answer=True,
        options=(
            ClarificationOption(
                option_id="opt_basmati",
                label="Basmati Rice",
                target_item_id="itm_1",
            ),
            ClarificationOption(
                option_id="opt_brown",
                label="Brown Rice",
                target_item_id="itm_2",
            ),
        ),
    )
    q2 = ClarificationQuestion(
        question_id="q_2",
        reason=ClarificationReason.AMBIGUOUS_UNIT_OR_QUANTITY,
        prompt="Specify pack size",
        allow_custom_answer=False,
        options=(ClarificationOption(option_id="opt_1kg", label="1 kg"),),
    )

    validated = validate_clarification_answers(
        pending_questions=(q1, q2),
        submitted_answers=(
            ClarificationAnswer(question_id="q_2", selected_option_id="opt_1kg"),
            ClarificationAnswer(question_id="q_1", answer_text="  Basmati \x00 brand  "),
        ),
    )
    assert [a.question_id for a in validated] == ["q_1", "q_2"]
    assert validated[0].answer_text == "Basmati brand"

    with pytest.raises(ClarificationValidationError, match="unknown question_id"):
        validate_clarification_answers(
            pending_questions=(q1,),
            submitted_answers=(ClarificationAnswer(question_id="q_bad", answer_text="x"),),
        )

    with pytest.raises(ClarificationValidationError, match="Duplicate clarification"):
        validate_clarification_answers(
            pending_questions=(q1,),
            submitted_answers=(
                ClarificationAnswer(question_id="q_1", selected_option_id="opt_basmati"),
                ClarificationAnswer(question_id="q_1", selected_option_id="opt_brown"),
            ),
        )

    with pytest.raises(ClarificationValidationError, match="not permitted"):
        validate_clarification_answers(
            pending_questions=(q2,),
            submitted_answers=(ClarificationAnswer(question_id="q_2", answer_text="2 kg"),),
        )

    raw_qs = serialize_clarification_questions((q1, q2))
    assert deserialize_clarification_questions(raw_qs) == (q1, q2)

    history = (ClarificationRoundRecord(round_number=1, questions=(q1, q2), answers=validated),)
    raw_hist = serialize_clarification_history(history)
    assert deserialize_clarification_history(raw_hist) == history


def test_structured_llm_port_protocol_is_provider_neutral() -> None:
    class _FakeClient:
        @property
        def capabilities(self) -> LLMProviderCapabilities:
            return LLMProviderCapabilities(provider_name="fake", model="fake-v1")

        async def generate_structured(
            self,
            request: StructuredLLMRequest,
        ) -> StructuredLLMResponse:
            return StructuredLLMResponse(
                raw_json_text=request.user_payload_json,
                provider_name="fake",
                model="fake-v1",
                latency_ms=10,
            )

    client: StructuredLLMClient = _FakeClient()
    assert client.capabilities.provider_name == "fake"
