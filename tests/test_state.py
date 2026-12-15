
from langchain_core.messages import HumanMessage

from app.graph.lifecycle import (
    initialize_request,
    finalize_request
)


def test_new_request():

    state = initialize_request({
        "messages": [
            HumanMessage(
                content="Create a support ticket"
            )
        ]
    })

    assert state["request_id"].startswith("REQ-")
    assert state["session_id"].startswith("SES-")
    assert state["request_status"] == "processing"
    assert state["employee_id"] is None
    assert state["issue"] is None


def test_continue_pending_request():

    state = {
        "request_id": "REQ-001",
        "session_id": "SES-001",
        "request_status": "awaiting_input",
        "pending_intent": "ticket_creation",
        "employee_id": "EMP1024",
        "request_messages": [
            "Create a support ticket",
            "EMP1024"
        ],
        "messages": [
            HumanMessage(
                content="VPN connection failure"
            )
        ]
    }

    updated = {
        **state,
        **initialize_request(state)
    }

    assert updated["request_id"] == "REQ-001"
    assert updated["employee_id"] == "EMP1024"

    assert updated["request_messages"][-1] == (
        "VPN connection failure"
    )


def test_clear_stale_context():

    state = {
        "session_id": "SES-001",
        "request_id": "REQ-001",
        "request_status": "completed",
        "employee_id": "EMP1024",
        "ticket_id": "TKT48907D73",
        "issue": "VPN connection failure",
        "messages": [
            HumanMessage(
                content="Create a support ticket"
            )
        ]
    }

    updated = {
        **state,
        **initialize_request(state)
    }

    assert updated["session_id"] == "SES-001"
    assert updated["request_id"] != "REQ-001"

    assert updated["employee_id"] is None
    assert updated["ticket_id"] is None
    assert updated["issue"] is None
    assert updated["tool_result"] is None


def test_awaiting_input():

    state = finalize_request({
        "request_id": "REQ-001",
        "intent": "ticket_creation",
        "missing_info": "Provide employee ID"
    })

    assert state["request_status"] == (
        "awaiting_input"
    )

    assert state["pending_intent"] == (
        "ticket_creation"
    )


def test_completed_request():

    state = finalize_request({
        "request_id": "REQ-001",
        "intent": "ticket_lookup",
        "missing_info": None,
        "error": None
    })

    assert state["request_status"] == "completed"
    assert state["pending_intent"] is None
    assert state["request_completed_at"] is not None


def test_failed_request():

    state = finalize_request({
        "request_id": "REQ-001",
        "error": "Tool execution failed"
    })

    assert state["request_status"] == "failed"
    assert state["pending_intent"] is None
