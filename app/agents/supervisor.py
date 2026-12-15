from app.graph.state import ITAssistState
from app.knowledge.query_scope import requires_clarification, CLARIFICATION


def has_value(value) -> bool:

    return (
        isinstance(value, str)
        and bool(value.strip())
    )


# ==========================================
# Supervisor delegation
# ==========================================

def delegate(
    state: ITAssistState,
    agent: str,
    route: str,
    reason: str
) -> dict:

    return {
        "assigned_agent": agent,

        "supervisor_action": "delegate",

        "supervisor_route": route,

        "supervisor_reason": reason,

        "delegation_count": (
            state.get("delegation_count", 0) + 1
        ),

        "current_node": "supervisor"
    }


# ==========================================
# Clarification handling
# ==========================================

def clarify(
    message: str,
    missing_fields=None
) -> dict:

    return {
        "assigned_agent": "clarification_handler",

        "supervisor_action": "clarify",

        "supervisor_route": "response",

        "supervisor_reason": message,

        "missing_info": message,

        "missing_fields": (
            missing_fields or []
        ),

        "current_node": "supervisor"
    }


# ==========================================
# Reject invalid workflow transitions
# ==========================================

def reject(
    reason: str,
    error_code: str
) -> dict:

    return {
        "assigned_agent": "error_handler",

        "supervisor_action": "reject",

        "supervisor_route": "response",

        "supervisor_reason": reason,

        "error": reason,

        "error_code": error_code,

        "current_node": "supervisor"
    }


# ==========================================
# Main supervisor node
# ==========================================

def supervisor_node(
    state: ITAssistState
) -> dict:

    intent = state.get("intent")

    if state.get("error_code") == "AI_SECURITY_REJECTED":
        return {**reject("Security policy rejected request.", "AI_SECURITY_REJECTED"),
                "missing_info": None, "missing_fields": []}

    # Preserve upstream errors.

    if state.get("error"):

        return reject(
            reason="Upstream operation failed.",
            error_code=(
                state.get("error_code")
                or "UPSTREAM_FAILURE"
            )
        )

    # Validate the request lifecycle.

    if state.get("request_status") != "processing":

        return reject(
            reason="Invalid request lifecycle status.",
            error_code="INVALID_REQUEST_STATUS"
        )

    if not has_value(state.get("request_id")):

        return reject(
            reason="Request ID is missing.",
            error_code="MISSING_REQUEST_ID"
        )

    # Prevent multiple delegations within
    # the same request.

    if state.get("delegation_count", 0) >= 1:

        return reject(
            reason="Delegation limit exceeded.",
            error_code="DELEGATION_LIMIT_EXCEEDED"
        )

    
    # Validate consistency between the active
    # pending operation and the classified intent.

    pending_intent = state.get("pending_intent")

    if pending_intent and intent != pending_intent:

        return {
            **clarify(
                message=(
                    "A different request is already "
                    "in progress. Please complete it "
                    "or type /cancel before starting "
                    "another operation."
                ),
                missing_fields=list(
                    state.get("missing_fields", [])
                )
            ),

            "intent": pending_intent,

            "topic_conflict": True,

            "request_messages": list(
                state.get("request_messages", [])
            )[:-1],

            "rejected_message_count": (
                state.get("rejected_message_count", 0) + 1
            )
        }


    # Block conflicting business operations.

    if state.get("topic_conflict"):

        return clarify(
            message=(
                state.get("missing_info")
                or "Please complete or cancel "
                   "your pending request."
            ),

            missing_fields=state.get(
                "missing_fields", []
            )
        )
    
    # Respect missing information detected
    # by the intent classifier.

    if state.get("missing_info"):

        return clarify(
            message=state["missing_info"],
            missing_fields=state.get(
                "missing_fields", []
            )
        )

    # --------------------------------------
    # Knowledge specialist
    # --------------------------------------

    if intent == "knowledge_search":

        if not has_value(state.get("query")):

            return clarify(
                "Please describe your IT issue.",
                ["query"]
            )

        if requires_clarification(state["query"]):
            return clarify(CLARIFICATION, ["query"])

        return delegate(
            state=state,
            agent="knowledge_agent",
            route="knowledge_search",
            reason="IT knowledge request detected."
        )

    # --------------------------------------
    # Ticket lookup specialist
    # --------------------------------------

    if intent == "ticket_lookup":

        ticket_id = state.get("ticket_id")

        employee_id = state.get("employee_id")

        if (
            not has_value(ticket_id)
            and not has_value(employee_id)
        ):

            return clarify(
                "Please provide your employee ID "
                "or ticket ID.",
                ["employee_id_or_ticket_id"]
            )

        return delegate(
            state=state,
            agent="ticket_agent",
            route="ticket_lookup",
            reason="Ticket lookup request validated."
        )

    # --------------------------------------
    # Ticket creation specialist
    # --------------------------------------

    if intent == "ticket_creation":

        employee_id = state.get("employee_id")

        issue = state.get("issue")

        missing_fields = []

        if not has_value(employee_id):

            missing_fields.append("employee_id")

        if not has_value(issue):

            missing_fields.append("issue")

        if "employee_id" in missing_fields:

            return clarify(
                "Please provide your employee ID.",
                missing_fields
            )

        if "issue" in missing_fields:

            return clarify(
                "Please describe the IT issue "
                "you want to report.",
                missing_fields
            )

        return delegate(
            state=state,
            agent="ticket_agent",
            route="ticket_creation",
            reason="Required ticket parameters validated."
        )

    # --------------------------------------
    # General clarification
    # --------------------------------------

    if intent == "clarification":

        return clarify(
            "I can help with IT troubleshooting, "
            "ticket lookup, or ticket creation. "
            "What would you like to do?"
        )

    # --------------------------------------
    # Unsupported intent
    # --------------------------------------

    return reject(
        reason="Unsupported request intent.",
        error_code="UNSUPPORTED_INTENT"
    )


# ==========================================
# Controlled graph routing
# ==========================================

def route_after_supervisor(
    state: ITAssistState
) -> str:

    route = state.get("supervisor_route")

    allowed_routes = {
        "knowledge_search",
        "ticket_lookup",
        "ticket_creation",
        "response"
    }

    if route not in allowed_routes:

        raise ValueError(
            "Invalid supervisor route."
        )

    return route
