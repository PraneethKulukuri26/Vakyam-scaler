"""Explicit lifecycle states and transition rules for recordings, attempts, and links."""

from enum import StrEnum

from voice_engine.domain.recordings.exceptions import (
    InvalidRecordingTransitionError,
    RecordingAlreadyTranscribedError,
    RecordingDeletionPendingError,
    RecordingLinkValidationError,
    RecordingTranscriptionInProgressError,
)


class RecordingStatus(StrEnum):
    """Persistent lifecycle state for a workspace recording."""

    UPLOADED = "uploaded"
    TRANSCRIBING = "transcribing"
    TRANSCRIBED = "transcribed"
    FAILED = "failed"
    DELETE_PENDING = "delete_pending"


class TranscriptionAttemptStatus(StrEnum):
    """Persistent lifecycle state for an individual transcription execution attempt."""

    IN_PROGRESS = "in_progress"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ParentLifecycleStatus(StrEnum):
    """Persistent deletion-guard status on parent users and workspaces."""

    ACTIVE = "active"
    DELETING = "deleting"


class RecordingLinkType(StrEnum):
    """Relationship semantic between a workspace recording and a list artifact."""

    ATTACHED = "attached"
    CREATED_FROM = "created_from"
    UPDATED_FROM = "updated_from"


def validate_can_begin_attempt(
    status: RecordingStatus,
    *,
    force: bool,
) -> None:
    """Enforce allowed recording states prior to starting a transcription attempt."""
    if status == RecordingStatus.DELETE_PENDING:
        raise RecordingDeletionPendingError(
            "Cannot transcribe a recording whose deletion is in progress."
        )
    if status == RecordingStatus.TRANSCRIBING:
        raise RecordingTranscriptionInProgressError()
    if status == RecordingStatus.TRANSCRIBED and not force:
        raise RecordingAlreadyTranscribedError()
    if status not in {
        RecordingStatus.UPLOADED,
        RecordingStatus.FAILED,
        RecordingStatus.TRANSCRIBED,
    }:
        raise InvalidRecordingTransitionError(
            f"Cannot start transcription from recording status '{status.value}'."
        )


def validate_can_mark_delete_pending(status: RecordingStatus) -> None:
    """Enforce allowed transitions into DELETE_PENDING."""
    if status == RecordingStatus.TRANSCRIBING:
        raise RecordingTranscriptionInProgressError(
            "Cannot delete a recording while a transcription attempt is in progress."
        )
    if status not in {
        RecordingStatus.UPLOADED,
        RecordingStatus.TRANSCRIBED,
        RecordingStatus.FAILED,
        RecordingStatus.DELETE_PENDING,
    }:
        raise InvalidRecordingTransitionError(
            f"Cannot delete recording from status '{status.value}'."
        )


def validate_link_type_revision_rule(
    link_type: RecordingLinkType,
    revision_number: int | None,
) -> None:
    """Enforce Phase 2 provenance constraints tying CREATED_FROM/UPDATED_FROM to real revisions."""
    if link_type == RecordingLinkType.ATTACHED:
        if revision_number is not None:
            raise RecordingLinkValidationError(
                "ATTACHED recording links must not specify a revision_number."
            )
        return

    if revision_number is None or revision_number < 1:
        raise RecordingLinkValidationError(
            f"Provenance link type '{link_type.value}' requires a valid positive revision_number."
        )
