from datetime import datetime, timedelta, timezone

import pytest

from app.approvals.contracts import (
    ApprovalAction,
    ApprovalCommand,
    ApprovalPolicyContext,
    ApprovalStatus
)

from app.approvals.policy import (
    ApprovalPolicy
)

from app.approvals.lifecycle import (
    ApprovalLifecycleError,
    ApprovalLifecycleService
)


@pytest.fixture
def now():

    return datetime(
        2026, 12, 11, 10, 0,
        tzinfo=timezone.utc
    )


@pytest.fixture
def context():

    return ApprovalPolicyContext(
        request_id="REQ-001",
        employee_id="EMP1024",
        issue="Unable to connect to VPN",
        duplicate_detected=True,
        match_type="similarity",
        similarity_score=0.95,
        existing_ticket_id="TKT001"
    )


@pytest.fixture
def lifecycle():

    return ApprovalLifecycleService()


@pytest.fixture
def approval(context, lifecycle, now):

    result = ApprovalPolicy().evaluate(context)

    return lifecycle.create_approval(
        context=context,
        policy_result=result,
        session_id="SESSION-001",
        category="VPN",
        priority="High",
        now=now
    )


def make_command(
    approval,
    action=ApprovalAction.APPROVE
):

    return ApprovalCommand(
        approval_id=approval.approval_id,
        action=action,
        actor_id="EMP1024",
        reason="Reviewed existing ticket."
    )


# ==============================================
# TEST 1
# ==============================================

def test_create_pending_approval(approval):

    assert approval.status == ApprovalStatus.PENDING

    assert approval.approval_id.startswith("APR-")

    assert approval.request_id == "REQ-001"


# ==============================================
# TEST 2
# ==============================================

def test_default_expiration(approval):

    assert (
        approval.expires_at - approval.created_at
        == timedelta(minutes=30)
    )


# ==============================================
# TEST 3
# ==============================================

def test_custom_expiration(context, now):

    lifecycle = ApprovalLifecycleService(
        expiration_minutes=60
    )

    approval = lifecycle.create_approval(
        context=context,
        policy_result=ApprovalPolicy().evaluate(context),
        session_id="SESSION-001",
        category="VPN",
        priority="High",
        now=now
    )

    assert (
        approval.expires_at - approval.created_at
        == timedelta(minutes=60)
    )


# ==============================================
# TESTS 4-7
# ==============================================

@pytest.mark.parametrize(
    "minutes",
    [0, -1, 1441, True]
)
def test_invalid_expiration_configuration(minutes):

    with pytest.raises(ValueError):

        ApprovalLifecycleService(
            expiration_minutes=minutes
        )


# ==============================================
# TESTS 8-10
# ==============================================

@pytest.mark.parametrize(
    "action, expected_status",
    [
        (
            ApprovalAction.APPROVE,
            ApprovalStatus.APPROVED
        ),
        (
            ApprovalAction.REJECT,
            ApprovalStatus.REJECTED
        ),
        (
            ApprovalAction.CANCEL,
            ApprovalStatus.CANCELLED
        )
    ]
)
def test_valid_status_transitions(
    approval,
    lifecycle,
    now,
    action,
    expected_status
):

    result = lifecycle.apply_decision(
        approval,
        make_command(approval, action),
        now=now + timedelta(minutes=1)
    )

    assert result.status == expected_status

    assert result.decided_by == "EMP1024"

    assert result.decided_at is not None

    assert approval.status == ApprovalStatus.PENDING


# ==============================================
# TEST 11
# ==============================================

def test_not_expired_before_deadline(
    approval,
    lifecycle,
    now
):

    assert lifecycle.is_expired(
        approval,
        now + timedelta(minutes=29)
    ) is False


# ==============================================
# TEST 12
# ==============================================

def test_expired_at_deadline(
    approval,
    lifecycle,
    now
):

    assert lifecycle.is_expired(
        approval,
        now + timedelta(minutes=30)
    ) is True


# ==============================================
# TEST 13
# ==============================================

def test_expiration_transition(
    approval,
    lifecycle,
    now
):

    result = lifecycle.expire_if_required(
        approval,
        now + timedelta(minutes=31)
    )

    assert result.status == ApprovalStatus.EXPIRED

    assert result.decided_by == "SYSTEM"


# ==============================================
# TEST 14
# ==============================================

def test_approval_after_expiration(
    approval,
    lifecycle,
    now
):

    result = lifecycle.apply_decision(
        approval,
        make_command(approval),
        now + timedelta(minutes=30)
    )

    assert result.status == ApprovalStatus.EXPIRED


# ==============================================
# TESTS 15-17
# ==============================================

@pytest.mark.parametrize(
    "action",
    [
        ApprovalAction.APPROVE,
        ApprovalAction.REJECT,
        ApprovalAction.CANCEL
    ]
)
def test_terminal_transition_blocked(
    approval,
    lifecycle,
    now,
    action
):

    terminal = lifecycle.apply_decision(
        approval,
        make_command(approval, action),
        now + timedelta(minutes=1)
    )

    with pytest.raises(ApprovalLifecycleError):

        lifecycle.apply_decision(
            terminal,
            make_command(approval),
            now + timedelta(minutes=2)
        )


# ==============================================
# TEST 18
# ==============================================

def test_expired_transition_blocked(
    approval,
    lifecycle,
    now
):

    expired = lifecycle.expire_if_required(
        approval,
        now + timedelta(minutes=31)
    )

    with pytest.raises(ApprovalLifecycleError):

        lifecycle.apply_decision(
            expired,
            make_command(approval),
            now + timedelta(minutes=32)
        )


# ==============================================
# TEST 19
# ==============================================

def test_wrong_approval_id(
    approval,
    lifecycle,
    now
):

    command = ApprovalCommand(
        approval_id="APR-WRONG",
        action=ApprovalAction.APPROVE,
        actor_id="EMP1024"
    )

    with pytest.raises(ApprovalLifecycleError):

        lifecycle.apply_decision(
            approval,
            command,
            now
        )


# ==============================================
# TEST 20
# ==============================================

def test_creation_without_approval_requirement(
    lifecycle,
    now
):

    context = ApprovalPolicyContext(
        request_id="REQ-001",
        employee_id="EMP1024",
        issue="Laptop keyboard broken"
    )

    result = ApprovalPolicy().evaluate(context)

    with pytest.raises(ApprovalLifecycleError):

        lifecycle.create_approval(
            context=context,
            policy_result=result,
            session_id="SESSION-001",
            category="Hardware",
            priority="Medium",
            now=now
        )


# ==============================================
# TEST 21
# ==============================================

def test_policy_result_mismatch(
    context,
    lifecycle,
    now
):

    other_context = ApprovalPolicyContext(
        request_id="REQ-002",
        employee_id="EMP1024",
        issue="Laptop keyboard broken"
    )

    other_result = ApprovalPolicy().evaluate(
        other_context
    )

    with pytest.raises(ApprovalLifecycleError):

        lifecycle.create_approval(
            context=context,
            policy_result=other_result,
            session_id="SESSION-001",
            category="VPN",
            priority="High",
            now=now
        )


# ==============================================
# TEST 22
# ==============================================

def test_naive_decision_time(
    approval,
    lifecycle
):

    with pytest.raises(ValueError):

        lifecycle.apply_decision(
            approval,
            make_command(approval),
            datetime(2026, 12, 11, 10, 1)
        )


# ==============================================
# TEST 23
# ==============================================

def test_decision_before_creation(
    approval,
    lifecycle,
    now
):

    with pytest.raises(ApprovalLifecycleError):

        lifecycle.apply_decision(
            approval,
            make_command(approval),
            now - timedelta(minutes=1)
        )


# ==============================================
# TEST 24
# ==============================================

def test_terminal_approval_does_not_expire(
    approval,
    lifecycle,
    now
):

    approved = lifecycle.apply_decision(
        approval,
        make_command(approval),
        now + timedelta(minutes=1)
    )

    result = lifecycle.expire_if_required(
        approved,
        now + timedelta(hours=2)
    )

    assert result.status == ApprovalStatus.APPROVED

    assert result == approved


# ==============================================
# TEST 25
# ==============================================

def test_approval_ids_are_unique(lifecycle):

    identifiers = {
        lifecycle.generate_approval_id()
        for _ in range(100)
    }

    assert len(identifiers) == 100