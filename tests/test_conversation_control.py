
import pytest

from app.graph.conversation_control import (
    route_after_initialization,
    cancel_request_node
)


@pytest.fixture
def pending_state():

    return {
        "session_id": "SES-TEST-001",

        "request_id": "REQ-TEST-001",

        "request_status": "processing",

        "intent": "ticket_creation",

        "pending_intent": "ticket_creation",

        "employee_id": "EMP1024",

        "ticket_id": None,

        "issue": None,

        "missing_fields": ["issue"],

        "delegation_count": 0,

        "request_messages": [
            "Create a support ticket",
            "EMP1024",
            "/cancel"
        ],

        "query": "/cancel"
    }


# Test 1: Cancel command routing

def test_cancel_command_routing():

    result = route_after_initialization({
        "query": "/cancel"
    })

    assert result == "cancel_request"


# Test 2: Case insensitive cancellation

def test_case_insensitive_cancel():

    result = route_after_initialization({
        "query": " /CANCEL "
    })

    assert result == "cancel_request"


# Test 3: Normal request routing

def test_normal_request_routing():

    result = route_after_initialization({
        "query": "Check ticket TKT48907D73"
    })

    assert result == "decision"


# Test 4: Cancel a pending request

def test_cancel_pending_request(pending_state):

    result = cancel_request_node(pending_state)

    assert result["request_status"] == "cancelled"

    assert result["pending_intent"] is None

    assert result["cancelled_at"] is not None

    assert result["error"] is None


# Test 5: Clear transactional context

def test_clear_cancelled_context(pending_state):

    result = cancel_request_node(pending_state)

    assert result["employee_id"] is None

    assert result["ticket_id"] is None

    assert result["issue"] is None

    assert result["missing_fields"] == []

    assert result["request_messages"] == []

    assert result["tool_result"] is None

    assert result["delegation_count"] == 0


# Test 6: Preserve session and request identity

def test_preserve_identity(pending_state):

    updates = cancel_request_node(pending_state)

    result = {
        **pending_state,
        **updates
    }

    assert result["session_id"] == "SES-TEST-001"

    assert result["request_id"] == "REQ-TEST-001"


# Test 7: Cancel without pending request

def test_cancel_without_pending_request():

    result = cancel_request_node({
        "pending_intent": None,
        "delegation_count": 0
    })

    assert result["request_status"] == "completed"

    assert result["error"] is None

    assert "no pending request" in (
        result["final_response"].lower()
    )


# Test 8: Prevent cancellation after delegation

def test_cancel_after_delegation(pending_state):

    result = cancel_request_node({
        **pending_state,
        "delegation_count": 1
    })

    assert result["request_status"] == "failed"

    assert result["error_code"] == (
        "CANCELLATION_NOT_ALLOWED"
    )
