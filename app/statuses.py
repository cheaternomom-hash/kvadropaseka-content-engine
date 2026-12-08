"""Draft workflow states and guarded transitions."""
from enum import StrEnum


class DraftStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"


ALLOWED_TRANSITIONS: dict[DraftStatus, set[DraftStatus]] = {
    DraftStatus.DRAFT: {DraftStatus.IN_REVIEW},
    DraftStatus.IN_REVIEW: {DraftStatus.CHANGES_REQUESTED, DraftStatus.APPROVED, DraftStatus.REJECTED},
    DraftStatus.CHANGES_REQUESTED: {DraftStatus.DRAFT, DraftStatus.IN_REVIEW},
    DraftStatus.APPROVED: {DraftStatus.IN_REVIEW, DraftStatus.PUBLISHED},
    DraftStatus.REJECTED: {DraftStatus.DRAFT},
    DraftStatus.PUBLISHED: set(),
}


class InvalidStatusTransition(ValueError):
    """Raised when a requested workflow transition is not allowed."""


def transition_status(current: DraftStatus | str, target: DraftStatus | str) -> DraftStatus:
    """Validate a transition and return the new status."""
    current_status = DraftStatus(current)
    target_status = DraftStatus(target)
    if target_status not in ALLOWED_TRANSITIONS[current_status]:
        raise InvalidStatusTransition(f"Transition is not allowed: {current_status.value} -> {target_status.value}")
    return target_status
