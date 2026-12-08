import pytest

from app.statuses import DraftStatus, InvalidStatusTransition, transition_status


def test_valid_transition_to_review():
    assert transition_status(DraftStatus.DRAFT, DraftStatus.IN_REVIEW) == DraftStatus.IN_REVIEW


def test_review_can_be_approved():
    assert transition_status("in_review", "approved") == DraftStatus.APPROVED


def test_review_can_request_changes():
    assert transition_status("in_review", "changes_requested") == DraftStatus.CHANGES_REQUESTED


def test_published_is_terminal():
    with pytest.raises(InvalidStatusTransition):
        transition_status("published", "draft")


def test_invalid_transition_is_rejected():
    with pytest.raises(InvalidStatusTransition):
        transition_status("draft", "approved")
