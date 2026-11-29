"""Processing run lifecycle state machine and transition validation."""

from enum import StrEnum

from voice_engine.domain.processing.exceptions import ProcessingStateConflictError


class ProcessingRunStatus(StrEnum):
    """Authoritative lifecycle states for a voice intelligence ProcessingRun."""

    RUNNING = "running"
    AWAITING_CLARIFICATION = "awaiting_clarification"
    APPLIED = "applied"
    NO_OP = "no_op"
    FAILED = "failed"
    NOT_IMPLEMENTED = "not_implemented"
    CANCELLED = "cancelled"
    STALE = "stale"
    EXPIRED = "expired"


NON_TERMINAL_PROCESSING_STATUSES: frozenset[ProcessingRunStatus] = frozenset(
    {
        ProcessingRunStatus.RUNNING,
        ProcessingRunStatus.AWAITING_CLARIFICATION,
    }
)

TERMINAL_PROCESSING_STATUSES: frozenset[ProcessingRunStatus] = frozenset(
    {
        ProcessingRunStatus.APPLIED,
        ProcessingRunStatus.NO_OP,
        ProcessingRunStatus.FAILED,
        ProcessingRunStatus.NOT_IMPLEMENTED,
        ProcessingRunStatus.CANCELLED,
        ProcessingRunStatus.STALE,
        ProcessingRunStatus.EXPIRED,
    }
)

ALLOWED_PROCESSING_TRANSITIONS: dict[ProcessingRunStatus, frozenset[ProcessingRunStatus]] = {
    ProcessingRunStatus.RUNNING: frozenset(
        {
            ProcessingRunStatus.AWAITING_CLARIFICATION,
            ProcessingRunStatus.APPLIED,
            ProcessingRunStatus.NO_OP,
            ProcessingRunStatus.NOT_IMPLEMENTED,
            ProcessingRunStatus.FAILED,
            ProcessingRunStatus.CANCELLED,
            ProcessingRunStatus.STALE,
        }
    ),
    ProcessingRunStatus.AWAITING_CLARIFICATION: frozenset(
        {
            ProcessingRunStatus.RUNNING,
            ProcessingRunStatus.STALE,
            ProcessingRunStatus.EXPIRED,
            ProcessingRunStatus.CANCELLED,
        }
    ),
    ProcessingRunStatus.APPLIED: frozenset(),
    ProcessingRunStatus.NO_OP: frozenset(),
    ProcessingRunStatus.FAILED: frozenset(),
    ProcessingRunStatus.NOT_IMPLEMENTED: frozenset(),
    ProcessingRunStatus.CANCELLED: frozenset(),
    ProcessingRunStatus.STALE: frozenset(),
    ProcessingRunStatus.EXPIRED: frozenset(),
}


def validate_processing_transition(
    current: ProcessingRunStatus,
    target: ProcessingRunStatus,
) -> None:
    """Validate state transition invariants for a ProcessingRun."""
    allowed = ALLOWED_PROCESSING_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ProcessingStateConflictError(
            f"Cannot transition processing run from '{current.value}' to '{target.value}'."
        )
