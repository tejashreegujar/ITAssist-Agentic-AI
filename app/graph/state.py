from typing import (
    TypedDict,
    Annotated,
    Literal,
    Optional,
    Any
)

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


# ==========================================
# Request intent
# ==========================================

IntentType = Literal[
    "knowledge_search",
    "ticket_lookup",
    "ticket_creation",
    "clarification"
]


# ==========================================
# Request lifecycle status
# ==========================================

RequestStatus = Literal[
    "new",
    "processing",
    "awaiting_input",
    "awaiting_approval",
    "completed",
    "failed",
    "cancelled"
]


# ==========================================
# Priority
# ==========================================

PriorityType = Literal[
    "Low",
    "Medium",
    "High",
    "Critical"
]


# ==========================================
# Agent execution history
# ==========================================

class ExecutionEvent(TypedDict):

    request_id: str
    node: str
    status: str
    timestamp: str


# ==========================================
# Agent types
# ==========================================

AgentType = Literal[
    "knowledge_agent",
    "ticket_agent",
    "clarification_handler",
    "error_handler"
]


# ==========================================
# Supervisor actions
# ==========================================

SupervisorAction = Literal[
    "delegate",
    "clarify",
    "reject"
]


# ==========================================
# Supervisor routes
# ==========================================

SupervisorRoute = Literal[
    "knowledge_search",
    "ticket_lookup",
    "ticket_creation",
    "response"
]


# ==========================================
# Enterprise LangGraph State
# ==========================================

class ITAssistState(TypedDict, total=False):

    # --------------------------------------
    # Conversation-level state
    # --------------------------------------

    session_id: str

    messages: Annotated[
        list[BaseMessage],
        add_messages
    ]

    conversation_started_at: str

    execution_history: list[ExecutionEvent]

    # --------------------------------------
    # Request-level state
    # --------------------------------------

    request_id: str

    request_started_at: str

    request_completed_at: Optional[str]

    request_status: RequestStatus

    query: str

    request_messages: list[str]

    intent: Optional[IntentType]

    pending_intent: Optional[IntentType]

    # --------------------------------------
    # Employee and ticket information
    # --------------------------------------

    employee_id: Optional[str]

    ticket_id: Optional[str]

    issue: Optional[str]

    category: str

    priority: PriorityType

    # --------------------------------------
    # Supervisor orchestration
    # --------------------------------------

    assigned_agent: Optional[AgentType]

    supervisor_action: Optional[SupervisorAction]

    supervisor_route: Optional[SupervisorRoute]

    supervisor_reason: Optional[str]

    delegation_count: int

    # --------------------------------------
    # Missing information
    # --------------------------------------

    missing_info: Optional[str]

    missing_fields: list[str]

    # --------------------------------------
    # Tool execution
    # --------------------------------------

    tool_result: Optional[dict[str, Any]]

    current_node: Optional[str]

    # --------------------------------------
    # Error management
    # --------------------------------------

    error: Optional[str]

    error_code: Optional[str]

    retry_count: int

    # --------------------------------------
    # Final response
    # --------------------------------------

    final_response: Optional[str]

    # --------------------------------------
    # Future human approval
    # --------------------------------------

    approval_required: bool

    approval_status: Literal[
       "not_required",
        "pending",
        "approved",
        "rejected",
        "expired",
        "cancelled"
    ]
    approval_id: str | None

    approval_expires_at: str | None

    existing_ticket_id: str | None

    similarity_score: float

    match_type: str | None

    # --------------------------------------
    # Conversation control
    # --------------------------------------

    cancellation_reason: Optional[str]

    cancelled_at: Optional[str]

    topic_conflict: bool

    rejected_message_count: int

    # --------------------------------------
    # Grounded Knowledge Response State
    # Phase 5.5.6
    # --------------------------------------

    grounded_response_status: str | None

    knowledge_citations: list[dict]

    citation_validated: bool

    citation_count: int

    grounded_response_time_ms: float

    grounding_error_code: str | None


# ==========================================
# Grounding state initialization and reset
# ==========================================

def empty_grounding_state() -> dict:

    return {
        "grounded_response_status": None,

        "knowledge_citations": [],

        "citation_validated": False,

        "citation_count": 0,

        "grounded_response_time_ms": 0.0,

        "grounding_error_code": None
    }