from datetime import datetime, timedelta, timezone

import pytest

from pydantic import ValidationError

from app.approvals.contracts import (
    ApprovalAction,
    ApprovalCommand,
    ApprovalDecision,
    ApprovalPolicyContext,
    ApprovalPolicyResult,
    ApprovalReason,
    ApprovalRequest,
    ApprovalStatus,
    ApprovalType
)


def make_context(**changes):

    values = {
        "request_id": "REQ-001",
        "employee_id": "EMP1024",
        "issue": "VPN connection failure"
    }

    values.update(changes)

    return ApprovalPolicyContext(**values)


def make_approval(**changes):

    now = datetime(
        2026, 12, 11, 10, 0,
        tzinfo=timezone.utc
    )

    values = {
        "approval_id": "APR-001",
        "request_id": "REQ-001",
        "session_id": "SESSION-001",
        "employee_id": "EMP1024",
        "issue": "Unable to connect to VPN",
        "category": "VPN",
        "priority": "High",
        "approval_type":
            ApprovalType.SIMILARITY_DUPLICATE,
        "existing_ticket_id": "TKT001",
        "similarity_score": 0.95,
        "created_at": now,
        "expires_at":
            now + timedelta(minutes=30)
    }

    values.update(changes)

    return ApprovalRequest(**values)


# ==============================================
# TEST 1
# ==============================================

def test_valid_policy_context():

    context = make_context()

    assert context.employee_id == "EMP1024"

    assert context.duplicate_detected is False


# ==============================================
# TEST 2
# ==============================================

def test_identifier_normalization():

    context = make_context(
        employee_id=" emp1024 ",
        existing_ticket_id=" tkt001 ",
        match_type=" SIMILARITY "
    )

    assert context.employee_id == "EMP1024"

    assert context.existing_ticket_id == "TKT001"

    assert context.match_type == "similarity"


# ==============================================
# TESTS 3-6
# ==============================================

@pytest.mark.parametrize(
    "score",
    [-0.1, 1.1, float("nan"), float("inf")]
)
def test_invalid_similarity_score(score):

    with pytest.raises(ValidationError):

        make_context(similarity_score=score)


# ==============================================
# TESTS 7-9
# ==============================================

@pytest.mark.parametrize(
    "field",
    ["request_id", "employee_id", "issue"]
)
def test_required_fields(field):

    with pytest.raises(ValidationError):

        make_context(**{field: " "})


# ==============================================
# TEST 10
# ==============================================

def test_extra_fields_rejected():

    with pytest.raises(ValidationError):

        make_context(unexpected_field=True)


# ==============================================
# TEST 11
# ==============================================

def test_context_is_immutable():

    context = make_context()

    with pytest.raises(ValidationError):

        context.employee_id = "EMP9999"


# ==============================================
# TEST 12
# ==============================================

def test_valid_approval_request():

    approval = make_approval()

    assert approval.status == ApprovalStatus.PENDING

    assert approval.decided_at is None


# ==============================================
# TEST 13
# ==============================================

def test_invalid_expiration():

    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):

        make_approval(
            created_at=now,
            expires_at=now
        )


# ==============================================
# TEST 14
# ==============================================

def test_naive_datetime_rejected():

    with pytest.raises(ValidationError):

        make_approval(
            created_at=datetime(2026, 12, 11)
        )


# ==============================================
# TEST 15
# ==============================================

def test_invalid_priority():

    with pytest.raises(ValidationError):

        make_approval(priority="Unknown")


# ==============================================
# TEST 16
# ==============================================

def test_pending_with_decision_metadata():

    with pytest.raises(ValidationError):

        make_approval(
            decided_by="EMP1024"
        )


# ==============================================
# TEST 17
# ==============================================

def test_terminal_without_decision_metadata():

    with pytest.raises(ValidationError):

        make_approval(
            status=ApprovalStatus.APPROVED
        )


# ==============================================
# TEST 18
# ==============================================

def test_inconsistent_policy_result():

    with pytest.raises(ValidationError):

        ApprovalPolicyResult(
            decision=ApprovalDecision.ALLOW,
            reason=ApprovalReason.NO_DUPLICATE,
            message="Test",
            approval_required=True
        )


# ==============================================
# TEST 19
# ==============================================

def test_valid_approval_command():

    command = ApprovalCommand(
        approval_id="APR-001",
        action=ApprovalAction.APPROVE,
        actor_id="EMP1024"
    )

    assert command.action == ApprovalAction.APPROVE


# ==============================================
# TEST 20
# ==============================================

def test_invalid_approval_action():

    with pytest.raises(ValidationError):

        ApprovalCommand(
            approval_id="APR-001",
            action="force_approve",
            actor_id="EMP1024"
        )