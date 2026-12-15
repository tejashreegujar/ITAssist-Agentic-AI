from app.graph.state import empty_grounding_state
from app.graph.approval_state import (
    empty_approval_state,
    has_pending_approval
)
from uuid import uuid4
from datetime import datetime, timezone

from app.graph.state import (
    ITAssistState,
    empty_grounding_state
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def generate_request_id() -> str:
    return f"REQ-{uuid4().hex}"


def generate_session_id() -> str:
    return f"SES-{uuid4().hex}"


# ==========================================
# Execution event tracking
# ==========================================

def add_execution_event(
    state: ITAssistState,
    node: str,
    status: str
) -> list:

    history = list(
        state.get("execution_history", [])
    )

    history.append({
        "request_id": state.get("request_id", ""),
        "node": node,
        "status": status,
        "timestamp": utc_now()
    })

    # Keep local execution history bounded.
    return history[-100:]


# ==========================================
# Initialize or continue a request
# ==========================================

def initialize_request(
    state: ITAssistState
) -> dict:

    messages = state.get("messages", [])

    latest_query = next(
        (
            message.content
            for message in reversed(messages)
            if message.type == "human"
        ),
        ""
    )

    if not isinstance(latest_query, str):
        raise ValueError("Expected a text message.")

    session_id = (
        state.get("session_id")
        or generate_session_id()
    )

    conversation_started_at = (
        state.get("conversation_started_at")
        or utc_now()
    )

        # ==========================================
    # Phase 7.6 D.6
    # Preserve pending human approval
    # ==========================================

    if has_pending_approval(state):

        return {
            "query": latest_query,

            "request_status": "awaiting_approval",

            "request_completed_at": None,

            "final_response": None,

            "missing_info": None,

            "missing_fields": [],

            "current_node": "initialize_request",

            **empty_grounding_state()
        }

    # ==========================================
    # Continue an incomplete request
    # ==========================================

    if (
        state.get("request_status") == "awaiting_input"
        and state.get("pending_intent")
        and state.get("request_id")
    ):

        request_messages = list(
            state.get("request_messages", [])
        )

        request_messages.append(latest_query)

        return {
            "session_id": session_id,

            "query": latest_query,

            "request_messages": request_messages,

            "request_status": "processing",

            "missing_info": None,

            "missing_fields": list(
                state.get("missing_fields", [])
            ),

            "tool_result": None,

            "final_response": None,

            "error": None,

            "error_code": None,

            "current_node": "initialize_request",

            # Supervisor state

            "assigned_agent": None,

            "supervisor_action": None,

            "supervisor_route": None,

            "supervisor_reason": None,

            "topic_conflict": False,

            # ==================================
            # Phase 5.5.6
            # Reset grounded response state
            # ==================================

            **empty_grounding_state()
        }

    # ==========================================
    # Start a new business request
    # Clear data belonging to completed requests
    # ==========================================

    return {
        "session_id": session_id,

        "conversation_started_at":
            conversation_started_at,

        "request_id": generate_request_id(),

        "request_started_at": utc_now(),

        "request_completed_at": None,

        "request_status": "processing",

        "query": latest_query,

        "request_messages": [latest_query],

        "intent": None,

        "pending_intent": None,

        "employee_id": None,

        "ticket_id": None,

        "issue": None,

        "category": "General",

        "priority": "Medium",

        "missing_info": None,

        "missing_fields": [],

        "tool_result": None,

        "error": None,

        "error_code": None,

        "retry_count": 0,

        "final_response": None,

        "current_node": "initialize_request",

       # Phase 7.6 D.6
        # Reset approval context for a new request.

        **empty_approval_state(),

        # Supervisor state

        "assigned_agent": None,

        "supervisor_action": None,

        "supervisor_route": None,

        "supervisor_reason": None,

        "delegation_count": 0,

        # Cancellation state

        "cancellation_reason": None,

        "cancelled_at": None,

        # Conversation control state

        "topic_conflict": False,

        "rejected_message_count": 0,

        # ======================================
        # Phase 5.5.6
        # Reset grounded response state
        # ======================================

        **empty_grounding_state()
    }


# ==========================================
# Finalize the current request
# ==========================================

# ==========================================
# Finalize the current request
# Phase 7.6 D.6
# ==========================================

def finalize_request(
    state: ITAssistState
) -> dict:

    intent = state.get("intent")

    # Pending approval has priority over
    # normal completion and generic errors.

    if has_pending_approval(state):

        status = "awaiting_approval"

        pending_intent = (
            state.get("pending_intent")
            or intent
            or "ticket_creation"
        )

    elif state.get("error"):

        status = "failed"

        pending_intent = None

    elif (
        state.get("missing_info")
        and intent in (
            "ticket_creation",
            "ticket_lookup"
        )
    ):

        status = "awaiting_input"

        pending_intent = intent

    else:

        status = "completed"

        pending_intent = None

    return {
        "request_status": status,

        "pending_intent": pending_intent,

        "request_completed_at": (
            None
            if status in (
                "awaiting_input",
                "awaiting_approval"
            )
            else utc_now()
        ),

        "current_node": "finalize_request",

        "execution_history": add_execution_event(
            state,
            "finalize_request",
            status
        )
    }