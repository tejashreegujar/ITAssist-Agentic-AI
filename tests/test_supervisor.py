
import pytest

from app.agents.supervisor import (
    supervisor_node,
    route_after_supervisor
)


@pytest.fixture
def base_state():

    return {
        "request_id": "REQ-TEST-001",
        "request_status": "processing",
        "delegation_count": 0,
        "error": None,
        "missing_info": None,
        "missing_fields": []
    }


# Test 1: Knowledge delegation

def test_knowledge_delegation(base_state):

    result = supervisor_node({
        **base_state,
        "intent": "knowledge_search",
        "query": "How to reset VPN password?"
    })

    assert result["assigned_agent"] == "knowledge_agent"
    assert result["supervisor_action"] == "delegate"
    assert result["supervisor_route"] == "knowledge_search"
    assert result["delegation_count"] == 1


# Test 2: Ticket lookup delegation

def test_ticket_lookup_delegation(base_state):

    result = supervisor_node({
        **base_state,
        "intent": "ticket_lookup",
        "ticket_id": "TKT48907D73"
    })

    assert result["assigned_agent"] == "ticket_agent"
    assert result["supervisor_route"] == "ticket_lookup"


# Test 3: Ticket creation delegation

def test_ticket_creation_delegation(base_state):

    result = supervisor_node({
        **base_state,
        "intent": "ticket_creation",
        "employee_id": "EMP1024",
        "issue": "VPN connection failure"
    })

    assert result["supervisor_action"] == "delegate"
    assert result["supervisor_route"] == "ticket_creation"


# Test 4: Missing employee ID

def test_missing_employee_id(base_state):

    result = supervisor_node({
        **base_state,
        "intent": "ticket_creation",
        "issue": "VPN connection failure"
    })

    assert result["supervisor_action"] == "clarify"
    assert result["supervisor_route"] == "response"
    assert "employee_id" in result["missing_fields"]


# Test 5: Missing issue

def test_missing_issue(base_state):

    result = supervisor_node({
        **base_state,
        "intent": "ticket_creation",
        "employee_id": "EMP1024"
    })

    assert result["supervisor_action"] == "clarify"
    assert result["missing_fields"] == ["issue"]


# Test 6: Missing lookup parameters

def test_missing_lookup_parameters(base_state):

    result = supervisor_node({
        **base_state,
        "intent": "ticket_lookup"
    })

    assert result["supervisor_action"] == "clarify"
    assert result["supervisor_route"] == "response"


# Test 7: Upstream decision failure

def test_upstream_failure(base_state):

    result = supervisor_node({
        **base_state,
        "error": "Intent classification failed.",
        "error_code": "DECISION_FAILED"
    })

    assert result["supervisor_action"] == "reject"
    assert result["error_code"] == "DECISION_FAILED"
    assert result["supervisor_route"] == "response"


# Test 8: Invalid lifecycle transition

def test_invalid_request_status(base_state):

    result = supervisor_node({
        **base_state,
        "request_status": "completed",
        "intent": "ticket_creation"
    })

    assert result["supervisor_action"] == "reject"
    assert result["error_code"] == "INVALID_REQUEST_STATUS"


# Test 9: Delegation limit

def test_delegation_limit(base_state):

    result = supervisor_node({
        **base_state,
        "delegation_count": 1,
        "intent": "ticket_creation"
    })

    assert result["supervisor_action"] == "reject"

    assert result["error_code"] == (
        "DELEGATION_LIMIT_EXCEEDED"
    )


# Test 10: Unsupported intent

def test_unsupported_intent(base_state):

    result = supervisor_node({
        **base_state,
        "intent": "unknown_operation"
    })

    assert result["supervisor_action"] == "reject"
    assert result["error_code"] == "UNSUPPORTED_INTENT"


# Test 11: Invalid route

def test_invalid_route():

    with pytest.raises(ValueError):

        route_after_supervisor({
            "supervisor_route": "unknown_route"
        })


# Test 12: Valid route

def test_valid_route():

    route = route_after_supervisor({
        "supervisor_route": "ticket_lookup"
    })

    assert route == "ticket_lookup"

# ==========================================
# Day 4.3 - Supervisor safety tests
# ==========================================


def test_pending_intent_mismatch(base_state):

    result = supervisor_node({
        **base_state,

        "intent": "ticket_lookup",

        "pending_intent": "ticket_creation",

        "employee_id": "EMP1024",

        "ticket_id": "TKT48907D73",

        "missing_fields": ["issue"]
    })

    assert result["supervisor_action"] == "clarify"

    assert result["supervisor_route"] == "response"

    assert result["intent"] == "ticket_creation"

    assert result["topic_conflict"] is True


def test_topic_conflict_blocks_delegation(base_state):

    result = supervisor_node({
        **base_state,

        "intent": "ticket_creation",

        "pending_intent": "ticket_creation",

        "topic_conflict": True,

        "employee_id": "EMP1024",

        "issue": "VPN connection failure"
    })

    assert result["supervisor_action"] == "clarify"

    assert result["supervisor_route"] == "response"


def test_blank_employee_id(base_state):

    result = supervisor_node({
        **base_state,

        "intent": "ticket_creation",

        "employee_id": "   ",

        "issue": "VPN connection failure"
    })

    assert result["supervisor_action"] == "clarify"

    assert "employee_id" in result["missing_fields"]


def test_blank_issue(base_state):

    result = supervisor_node({
        **base_state,

        "intent": "ticket_creation",

        "employee_id": "EMP1024",

        "issue": "   "
    })

    assert result["supervisor_action"] == "clarify"

    assert "issue" in result["missing_fields"]


def test_missing_request_id(base_state):

    result = supervisor_node({
        **base_state,

        "request_id": None,

        "intent": "ticket_creation",

        "employee_id": "EMP1024",

        "issue": "VPN connection failure"
    })

    assert result["supervisor_action"] == "reject"

    assert result["error_code"] == "MISSING_REQUEST_ID"

    assert result["supervisor_route"] == "response"
