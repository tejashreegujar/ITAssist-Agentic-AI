from app.graph.state import empty_grounding_state
from langchain_core.messages import AIMessage

from app.graph.state import ITAssistState

from app.graph.lifecycle import utc_now
from app.graph.approval_state import (
    has_pending_approval,
    empty_approval_state
)


# ==========================================
# Conversation command routing
# ==========================================

# ==========================================
# Conversation command routing
# Phase 7.6 D.7
# ==========================================

def route_after_initialization(
    state: ITAssistState
) -> str:

    query = state.get("query") or ""

    # Pending approval must be handled
    # before any normal business operation.

    if has_pending_approval(state):

        return "response"

    # Preserve existing cancellation behavior.

    if query.strip().lower() == "/cancel":

        return "cancel_request"

    return "decision"

# ==========================================
# Request cancellation
# ==========================================

# ==========================================
# Cancel the current pending request
# Phase 5.5.6 - Grounding State Integration
# ==========================================

def cancel_request_node(
    state: ITAssistState
) -> dict:

    # ==========================================
    # Check whether a pending request exists
    # ==========================================

        # Prevent cancellation from clearing
    # a persisted pending approval.

    if has_pending_approval(state):

        response = (
            "Your request is awaiting human approval. "
            "Approval cancellation is not yet available. "
            "No additional ticket operation was performed."
        )

        return {
            **empty_grounding_state(),

            "request_status": "awaiting_approval",

            "request_completed_at": None,

            "final_response": response,

            "messages": [
                AIMessage(content=response)
            ]
        }
    
    pending_intent = state.get("pending_intent")

    request_id = state.get("request_id")

    delegation_count = state.get(
        "delegation_count",
        0
    )

    # ==========================================
    # No pending request
    # ==========================================

    if not pending_intent or not request_id:

        response = (
            "There is no pending request to cancel."
        )

        return {
            **empty_grounding_state(),

            "request_status": "completed",

            "pending_intent": None,

            "missing_info": None,

            "missing_fields": [],

            "tool_result": None,

            "error": None,

            "error_code": None,

            "final_response": response,

            "request_completed_at": utc_now(),

            "current_node": "cancel_request",

            "messages": [
                AIMessage(content=response)
            ]
        }

    # ==========================================
    # Prevent cancellation after delegation
    # ==========================================

    if delegation_count > 0:

        response = (
            "The request has already been delegated "
            "for processing and cannot be cancelled safely. "
            "Please verify the operation status."
        )

        return {
            **empty_grounding_state(),

            "request_status": "failed",

            "error": (
                "Cancellation rejected after delegation."
            ),

            "error_code": "CANCELLATION_NOT_ALLOWED",

            "final_response": response,

            "request_completed_at": utc_now(),

            "current_node": "cancel_request",

            "messages": [
                AIMessage(content=response)
            ]
        }

    # ==========================================
    # Cancel the pending request
    # ==========================================

    cancelled_at = utc_now()

    response = (
        "Your pending request has been cancelled "
        "successfully. You can start a new request."
    )

    return {
        # ======================================
        # Request lifecycle
        # ======================================

        "request_status": "cancelled",

        "request_completed_at": cancelled_at,

        "current_node": "cancel_request",

        # ======================================
        # Cancellation metadata
        # ======================================

        "cancellation_reason": "user_requested",

        "cancelled_at": cancelled_at,

        # ======================================
        # Clear pending request information
        # ======================================

        "intent": None,

        "pending_intent": None,

        "request_messages": [],

        "employee_id": None,

        "ticket_id": None,

        "issue": None,

        "category": "General",

        "priority": "Medium",

        "missing_info": None,

        "missing_fields": [],

        "tool_result": None,

        # ======================================
        # Clear error state
        # ======================================

        "error": None,

        "error_code": None,

        "retry_count": 0,

        # ======================================
        # Clear approval state
        # ======================================

        **empty_approval_state(),

        # ======================================
        # Clear supervisor state
        # ======================================

        "assigned_agent": None,

        "supervisor_action": None,

        "supervisor_route": None,

        "supervisor_reason": None,

        "delegation_count": 0,

        # ======================================
        # Clear conversation control state
        # ======================================

        "topic_conflict": False,

        "rejected_message_count": 0,

        # ======================================
        # Phase 5.5.6
        # Clear grounded knowledge state
        # ======================================

        **empty_grounding_state(),

        # ======================================
        # Deterministic cancellation response
        # ======================================

        "final_response": response,

        "messages": [
            AIMessage(content=response)
        ]
    }