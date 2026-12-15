from langgraph.graph import StateGraph, START, END
from app.observability.tracing import observe_node

from app.graph.state import ITAssistState

from app.graph.decision import decision_node

from app.agents.supervisor import (
    supervisor_node,
    route_after_supervisor
)
from app.graph.conversation_control import (
    route_after_initialization,
    cancel_request_node
)
from app.graph.lifecycle import (
    initialize_request,
    finalize_request,
    add_execution_event
)

from app.graph.nodes import (
    knowledge_search_node,
    ticket_lookup_node,
    ticket_creation_node,
    response_node
)


# ==========================================
# Execution tracking decorator
# ==========================================

def tracked_node(name, handler):

    def execute(state: ITAssistState):

        updates = handler(state)

        updated_state = {
            **state,
            **updates
        }

        status = (
            "failed"
            if updated_state.get("error")
            else "completed"
        )

        return {
            **updates,

            "current_node": name,

            "execution_history": add_execution_event(
                updated_state,
                name,
                status
            )
        }

    return observe_node(name, execute)


# ==========================================
# Enterprise supervisor workflow
# ==========================================

def build_graph(checkpointer=None):

    workflow = StateGraph(ITAssistState)

    # Request lifecycle initialization

    workflow.add_node(
        "initialize_request",
        tracked_node(
            "initialize_request",
            initialize_request
        )
    )

    workflow.add_node(
        "cancel_request",
        tracked_node(
            "cancel_request",
            cancel_request_node
        )
    )

    # Intent classification

    workflow.add_node(
        "decision",
        tracked_node(
            "decision",
            decision_node
        )
    )

    # Centralized supervisor

    workflow.add_node(
        "supervisor",
        tracked_node(
            "supervisor",
            supervisor_node
        )
    )

    # Existing business handlers

    workflow.add_node(
        "knowledge_search",
        tracked_node(
            "knowledge_search",
            knowledge_search_node
        )
    )

    workflow.add_node(
        "ticket_lookup",
        tracked_node(
            "ticket_lookup",
            ticket_lookup_node
        )
    )

    workflow.add_node(
        "ticket_creation",
        tracked_node(
            "ticket_creation",
            ticket_creation_node
        )
    )

    # Response generation

    workflow.add_node(
        "response",
        tracked_node(
            "response",
            response_node
        )
    )

    # Request finalization

    workflow.add_node(
        "finalize_request",
        observe_node("finalize_request", finalize_request)
    )

    # --------------------------------------
    # Graph transitions
    # --------------------------------------

    workflow.add_edge(
        START,
        "initialize_request"
    )

    workflow.add_conditional_edges(
        "initialize_request",
        route_after_initialization,
        {
            "decision": "decision",

            "cancel_request": "cancel_request",

            "response": "response"
        }
    )
    workflow.add_edge(
        "decision",
        "supervisor"
    )

    # Supervisor-controlled delegation

    workflow.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {
            "knowledge_search": "knowledge_search",

            "ticket_lookup": "ticket_lookup",

            "ticket_creation": "ticket_creation",

            "response": "response"
        }
    )

    # Business handlers return to response

    workflow.add_edge(
        "knowledge_search",
        "response"
    )

    workflow.add_edge(
        "ticket_lookup",
        "response"
    )

    workflow.add_edge(
        "ticket_creation",
        "response"
    )

    workflow.add_edge(
        "response",
        "finalize_request"
    )

    workflow.add_edge(
        "finalize_request",
        END
    )

    workflow.add_edge(
        "cancel_request",
        END
    )

    return workflow.compile(
        checkpointer=checkpointer
    )
