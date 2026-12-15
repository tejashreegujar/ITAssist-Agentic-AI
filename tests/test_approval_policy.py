import pytest

from app.approvals.contracts import (
    ApprovalDecision,
    ApprovalPolicyContext,
    ApprovalReason,
    ApprovalType
)

from app.approvals.policy import (
    ApprovalPolicy
)


def make_context(**changes):

    values = {
        "request_id": "REQ-001",
        "employee_id": "EMP1024",
        "issue": "Unable to connect to VPN"
    }

    values.update(changes)

    return ApprovalPolicyContext(**values)


# ==============================================
# TEST 1
# ==============================================

def test_no_duplicate_allows_creation():

    result = ApprovalPolicy().evaluate(
        make_context()
    )

    assert result.decision == ApprovalDecision.ALLOW

    assert result.reason == ApprovalReason.NO_DUPLICATE

    assert result.approval_required is False


# ==============================================
# TEST 2
# ==============================================

def test_exact_duplicate_blocked():

    context = make_context(
        duplicate_detected=True,
        match_type="exact",
        similarity_score=1.0,
        existing_ticket_id="TKT001"
    )

    result = ApprovalPolicy().evaluate(context)

    assert result.decision == ApprovalDecision.BLOCK

    assert result.reason == ApprovalReason.EXACT_DUPLICATE

    assert result.approval_required is False


# ==============================================
# TEST 3
# ==============================================

def test_similarity_requires_approval():

    context = make_context(
        duplicate_detected=True,
        match_type="similarity",
        similarity_score=0.95,
        existing_ticket_id="TKT001"
    )

    result = ApprovalPolicy().evaluate(context)

    assert (
        result.decision
        == ApprovalDecision.REQUIRE_APPROVAL
    )

    assert result.approval_required is True

    assert (
        result.approval_type
        == ApprovalType.SIMILARITY_DUPLICATE
    )


# ==============================================
# TEST 4
# ==============================================

def test_similarity_score_one_requires_approval():

    context = make_context(
        duplicate_detected=True,
        match_type="similarity",
        similarity_score=1.0,
        existing_ticket_id="TKT001"
    )

    result = ApprovalPolicy().evaluate(context)

    assert result.approval_required is True


# ==============================================
# TESTS 5-12
# ==============================================

@pytest.mark.parametrize(
    "changes",
    [
        {
            "match_type": "unknown"
        },
        {
            "duplicate_detected": False,
            "match_type": "exact"
        },
        {
            "duplicate_detected": False,
            "existing_ticket_id": "TKT001"
        },
        {
            "duplicate_detected": False,
            "similarity_score": 0.5
        },
        {
            "duplicate_detected": True,
            "match_type": "none"
        },
        {
            "duplicate_detected": True,
            "match_type": "similarity",
            "similarity_score": 0.95
        },
        {
            "duplicate_detected": True,
            "match_type": "similarity",
            "similarity_score": 0.0,
            "existing_ticket_id": "TKT001"
        },
        {
            "duplicate_detected": True,
            "match_type": "exact",
            "similarity_score": 0.8,
            "existing_ticket_id": "TKT001"
        }
    ]
)
def test_invalid_context_fails_closed(changes):

    context = make_context(**changes)

    result = ApprovalPolicy().evaluate(context)

    assert result.decision == ApprovalDecision.BLOCK

    assert (
        result.reason
        == ApprovalReason.INVALID_DUPLICATE_CONTEXT
    )

    assert result.approval_required is False


# ==============================================
# TEST 13
# ==============================================

def test_policy_is_deterministic():

    context = make_context(
        duplicate_detected=True,
        match_type="similarity",
        similarity_score=0.91,
        existing_ticket_id="TKT001"
    )

    policy = ApprovalPolicy()

    first = policy.evaluate(context)

    second = policy.evaluate(context)

    assert first == second


# ==============================================
# TEST 14
# ==============================================

def test_policy_version():

    result = ApprovalPolicy().evaluate(
        make_context()
    )

    assert result.policy_version == "1.0.0"


# ==============================================
# TEST 15
# ==============================================

def test_invalid_context_type():

    with pytest.raises(TypeError):

        ApprovalPolicy().evaluate({})