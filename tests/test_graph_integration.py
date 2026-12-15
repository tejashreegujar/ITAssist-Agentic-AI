from app.knowledge.grounding_contracts import (
    GeneratedKnowledgeAnswer
)

import app.knowledge.grounded_response as grounding_module
import json
import pytest

from langchain_core.messages import (
    HumanMessage,
    AIMessage
)

from langgraph.checkpoint.memory import InMemorySaver

from app.graph.decision import IntentDecision
from app.graph.workflow import build_graph

import app.graph.decision as decision_module
import app.graph.nodes as nodes_module


# ==========================================
# Mock Decision LLM
# ==========================================

class FakeDecisionModel:

    def invoke(self, messages):

        context = json.loads(
            messages[-1].content
        )

        query = context["latest_query"].strip()
        pending = context.get("pending_intent")

        if query.lower() == "create a support ticket":

            return IntentDecision(
                intent="ticket_creation"
            )

        if pending == "ticket_creation":

            if query == "EMP1024":

                return IntentDecision(
                    intent="ticket_creation",
                    employee_id="EMP1024"
                )

            if query.lower() == "vpn connection failure":

                return IntentDecision(
                    intent="ticket_creation",
                    issue=query,
                    category="VPN",
                    priority="High"
                )

        if query.startswith("Check ticket"):

            return IntentDecision(
                intent="ticket_lookup",
                ticket_id="TKT48907D73"
            )

        if "password" in query.lower():

            return IntentDecision(
                intent="knowledge_search"
            )

        return IntentDecision(
            intent="clarification"
        )
    
class FakeResponseModel:

    def invoke(self, messages):

        return AIMessage(
            content="Mock operation response."
        )

# ==========================================
# Mock Grounded Knowledge Response LLM
# ==========================================

class FakeGroundedResponseModel:

    def invoke(self, messages):

        return GeneratedKnowledgeAnswer(
            answer=(
                "Reset your VPN password using "
                "the company VPN portal."
            ),
            cited_article_ids=["KB001"],
            insufficient_evidence=False
        )



# ==========================================
# Pytest Fixture
# ==========================================


@pytest.fixture
def test_environment(monkeypatch):

    calls = {
        "ticket_creation": [],
        "ticket_lookup": [],
        "knowledge_search": []
    }

    monkeypatch.setattr(
        decision_module,
        "get_decision_model",
        lambda: FakeDecisionModel()
    )

    monkeypatch.setattr(
        nodes_module,
        "get_chat_model",
        lambda: FakeResponseModel()
    )

    monkeypatch.setattr(
        grounding_module,
        "get_structured_model",
        lambda schema: FakeGroundedResponseModel()
    )

    def fake_create_ticket(**kwargs):

        calls["ticket_creation"].append(kwargs)

        return {
            "success": True,
            "created": False,
            "message": "A matching unresolved ticket already exists.",
            "ticket": {
                "ticket_id": "TKT48907D73",
                "employee_id": kwargs["employee_id"],
                "issue": kwargs["issue"],
                "category": kwargs.get("category", "General"),
                "priority": kwargs.get("priority", "Medium"),
                "status": "Open"
            }
        }

    def fake_lookup_ticket(ticket_id):

        calls["ticket_lookup"].append(ticket_id)

        return {
            "success": True,
            "ticket": {
                "ticket_id": ticket_id,
                "employee_id": "EMP1024",
                "issue": "VPN connection failure",
                "category": "VPN",
                "priority": "High",
                "status": "Open"
            }
        }

    def fake_knowledge_search(query):

        calls["knowledge_search"].append(query)

        return [
            {
                "article_id": "KB001",
                "title": "VPN Password Reset",
                "category": "VPN",
                "content": (
                    "Reset your VPN password using "
                    "the company VPN portal."
                ),
                "version": 1,
                "source": "data/knowledge_base.json",
                "status": "published",
                "score": 0.92,
                "relevance_score": 0.92,
                "query_coverage": 1.0,
                "matched_terms": [
                    "vpn",
                    "password",
                    "reset"
                ],
                "unmatched_terms": [],
                "acceptance": {
                    "accepted": True,
                    "reason_code": "ACCEPTED",
                    "reason": "Relevant knowledge article.",
                    "meaningful_coverage": 1.0,
                    "anchor_matches": [
                        "vpn",
                        "password"
                    ]
                }
            }
        ]

    monkeypatch.setattr(
        nodes_module,
        "create_support_ticket",
        fake_create_ticket
    )

    monkeypatch.setattr(
        nodes_module,
        "lookup_ticket",
        fake_lookup_ticket
    )

    monkeypatch.setattr(
        nodes_module,
        "knowledge_search",
        fake_knowledge_search
    )

    graph = build_graph(
        checkpointer=InMemorySaver()
    )

    return graph, calls

# ==========================================
# Graph invocation helper
# ==========================================

def send_message(
    graph,
    message,
    thread_id="test-thread-001"
):

    return graph.invoke(
        {
            "messages": [
                HumanMessage(content=message)
            ]
        },
        config={
            "configurable": {
                "thread_id": thread_id
            }
        }
    )


# ==========================================
# Test 1: Multi-turn request lifecycle
# ==========================================

def test_multiturn_ticket_creation(test_environment):

    graph, calls = test_environment

    first = send_message(
        graph,
        "Create a support ticket"
    )

    assert first["request_status"] == "awaiting_input"
    assert first["pending_intent"] == "ticket_creation"

    assert first["missing_fields"] == [
        "employee_id",
        "issue"
    ]

    assert len(calls["ticket_creation"]) == 0

    second = send_message(
        graph,
        "EMP1024"
    )

    assert second["request_id"] == first["request_id"]
    assert second["employee_id"] == "EMP1024"
    assert second["missing_fields"] == ["issue"]

    assert len(calls["ticket_creation"]) == 0

    third = send_message(
        graph,
        "VPN connection failure"
    )

    assert third["request_id"] == first["request_id"]
    assert third["request_status"] == "completed"
    assert third["pending_intent"] is None
    assert third["missing_fields"] == []

    assert len(calls["ticket_creation"]) == 1

    assert calls["ticket_creation"][0][
        "employee_id"
    ] == "EMP1024"

    assert calls["ticket_creation"][0][
        "issue"
    ] == "VPN connection failure"


# ==========================================
# Test 2: Prevent stale context
# ==========================================

def test_stale_context_prevention(test_environment):

    graph, calls = test_environment

    send_message(
        graph,
        "Create a support ticket"
    )

    send_message(graph, "EMP1024")

    completed = send_message(
        graph,
        "VPN connection failure"
    )

    new_request = send_message(
        graph,
        "Create a support ticket"
    )

    assert new_request["session_id"] == (
        completed["session_id"]
    )

    assert new_request["request_id"] != (
        completed["request_id"]
    )

    assert new_request["employee_id"] is None
    assert new_request["ticket_id"] is None
    assert new_request["issue"] is None
    assert new_request["tool_result"] is None

    assert new_request["request_status"] == (
        "awaiting_input"
    )

    # No second ticket operation should execute.

    assert len(calls["ticket_creation"]) == 1


# ==========================================
# Test 3: Ticket lookup routing
# ==========================================

def test_ticket_lookup_routing(test_environment):

    graph, calls = test_environment

    result = send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    assert result["intent"] == "ticket_lookup"
    assert result["request_status"] == "completed"

    assert result["tool_result"]["tool"] == (
        "ticket_lookup"
    )

    assert calls["ticket_lookup"] == [
        "TKT48907D73"
    ]

    assert len(calls["ticket_creation"]) == 0


# ==========================================
# Test 4: Knowledge search routing
# ==========================================

def test_knowledge_search_routing(test_environment):

    graph, calls = test_environment

    result = send_message(
        graph,
        "My VPN password is not working"
    )

    assert result["intent"] == "knowledge_search"
    assert result["request_status"] == "completed"

    assert result["tool_result"]["tool"] == (
        "knowledge_search"
    )

    assert len(calls["knowledge_search"]) == 1
    assert len(calls["ticket_creation"]) == 0


# ==========================================
# Test 5: Session isolation
# ==========================================

def test_session_isolation(test_environment):

    graph, calls = test_environment

    first = send_message(
        graph,
        "Create a support ticket",
        thread_id="session-one"
    )

    second = send_message(
        graph,
        "Hello",
        thread_id="session-two"
    )

    assert first["session_id"] != second["session_id"]

    assert first["request_id"] != second["request_id"]

    assert second["pending_intent"] is None
    assert second["employee_id"] is None
    assert second["intent"] == "clarification"

    assert len(calls["ticket_creation"]) == 0


# ==========================================
# Test 6: Execution history
# ==========================================

def test_execution_history(test_environment):

    graph, calls = test_environment

    result = send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    history = result["execution_history"]

    executed_nodes = [
        event["node"]
        for event in history
    ]

    assert executed_nodes == [
        "initialize_request",
        "decision",
        "supervisor",
        "ticket_lookup",
        "response",
        "finalize_request"
    ]

    assert all(
        event["request_id"] == result["request_id"]
        for event in history
    )


# ==========================================
# Test 7: Decision failure handling
# ==========================================

def test_decision_failure(
    test_environment,
    monkeypatch
):

    graph, calls = test_environment

    class FailingDecisionModel:

        def invoke(self, messages):

            raise RuntimeError(
                "Simulated LLM failure"
            )

    monkeypatch.setattr(
        decision_module,
        "get_decision_model",
        lambda: FailingDecisionModel()
    )

    result = send_message(
        graph,
        "Create a support ticket"
    )

    assert result["request_status"] == "failed"

    assert result["error_code"] == "DECISION_FAILED"

    assert result["pending_intent"] is None

    assert len(calls["ticket_creation"]) == 0


# ==========================================
# Test 8: Response failure handling
# ==========================================

def test_ticket_response_does_not_require_llm(
    test_environment,
    monkeypatch
):

    graph, calls = test_environment

    def forbidden_model_call():

        pytest.fail(
            "Ticket responses must not invoke the LLM."
        )

    monkeypatch.setattr(
        nodes_module,
        "get_chat_model",
        forbidden_model_call
    )

    result = send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    assert result["request_status"] == "completed"

    assert result["error"] is None

    assert result["error_code"] is None

    assert result["intent"] == "ticket_lookup"

    assert result["assigned_agent"] == "ticket_agent"

    assert result["delegation_count"] == 1

    assert len(calls["ticket_lookup"]) == 1

    assert len(calls["ticket_creation"]) == 0

    assert result["tool_result"] is not None

    assert "TKT48907D73" in result["final_response"]

    assert result["knowledge_citations"] == []

    assert result["citation_validated"] is False
# ==========================================
# Day 4 - Conversation control tests
# ==========================================


def test_cancel_incomplete_request(
    test_environment
):

    graph, calls = test_environment

    first = send_message(
        graph,
        "Create a support ticket"
    )

    result = send_message(
        graph,
        "/cancel"
    )

    assert result["request_status"] == "cancelled"

    assert result["request_id"] == first["request_id"]

    assert result["session_id"] == first["session_id"]

    assert result["pending_intent"] is None

    assert len(calls["ticket_creation"]) == 0


def test_topic_switch_blocked(
    test_environment
):

    graph, calls = test_environment

    send_message(
        graph,
        "Create a support ticket"
    )

    pending = send_message(
        graph,
        "EMP1024"
    )

    result = send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    assert result["topic_conflict"] is True

    assert result["request_status"] == "awaiting_input"

    assert result["pending_intent"] == "ticket_creation"

    assert result["request_id"] == pending["request_id"]

    assert result["employee_id"] == "EMP1024"

    assert result["missing_fields"] == ["issue"]

    assert result["supervisor_action"] == "clarify"

    assert len(calls["ticket_lookup"]) == 0

    assert len(calls["ticket_creation"]) == 0


def test_rejected_message_removed(
    test_environment
):

    graph, calls = test_environment

    send_message(
        graph,
        "Create a support ticket"
    )

    result = send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    assert result["rejected_message_count"] == 1

    assert (
        "Check ticket TKT48907D73"
        not in result["request_messages"]
    )

    assert len(calls["ticket_creation"]) == 0


def test_new_request_after_cancel(
    test_environment
):

    graph, calls = test_environment

    send_message(
        graph,
        "Create a support ticket"
    )

    send_message(
        graph,
        "EMP1024"
    )

    cancelled = send_message(
        graph,
        "/cancel"
    )

    result = send_message(
        graph,
        "Create a support ticket"
    )

    assert result["session_id"] == cancelled["session_id"]

    assert result["request_id"] != cancelled["request_id"]

    assert result["employee_id"] is None

    assert result["issue"] is None

    assert result["request_status"] == "awaiting_input"

    assert result["delegation_count"] == 0

    assert result["cancelled_at"] is None

    assert len(calls["ticket_creation"]) == 0


def test_cancel_bypasses_llm(
    test_environment,
    monkeypatch
):

    graph, calls = test_environment

    send_message(
        graph,
        "Create a support ticket"
    )

    def forbidden_model_call():

        pytest.fail(
            "Cancellation must not invoke an LLM."
        )

    monkeypatch.setattr(
        decision_module,
        "get_decision_model",
        forbidden_model_call
    )

    monkeypatch.setattr(
        nodes_module,
        "get_chat_model",
        forbidden_model_call
    )

    result = send_message(
        graph,
        "/cancel"
    )

    assert result["request_status"] == "cancelled"

    assert len(calls["ticket_creation"]) == 0

    assert len(calls["ticket_lookup"]) == 0

    assert len(calls["knowledge_search"]) == 0

    assert result["execution_history"][-1]["node"] == (
        "cancel_request"
    )


def test_lookup_after_cancel(
    test_environment
):

    graph, calls = test_environment

    send_message(
        graph,
        "Create a support ticket"
    )

    send_message(
        graph,
        "/cancel"
    )

    result = send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    assert result["request_status"] == "completed"

    assert result["intent"] == "ticket_lookup"

    assert result["supervisor_action"] == "delegate"

    assert len(calls["ticket_lookup"]) == 1

    assert len(calls["ticket_creation"]) == 0

# ==========================================
# Day 4.3 - Advanced integration tests
# ==========================================


def test_repeated_cancellation(test_environment):

    graph, calls = test_environment

    send_message(
        graph,
        "Create a support ticket"
    )

    first = send_message(
        graph,
        "/cancel"
    )

    second = send_message(
        graph,
        "/cancel"
    )

    assert first["request_status"] == "cancelled"

    assert second["request_status"] == "completed"

    assert first["session_id"] == second["session_id"]

    assert first["request_id"] != second["request_id"]

    assert second["pending_intent"] is None

    assert "no pending request" in (
        second["final_response"].lower()
    )

    assert len(calls["ticket_creation"]) == 0


def test_continue_after_topic_conflict(
    test_environment
):

    graph, calls = test_environment

    first = send_message(
        graph,
        "Create a support ticket"
    )

    send_message(
        graph,
        "EMP1024"
    )

    conflict = send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    assert conflict["topic_conflict"] is True

    result = send_message(
        graph,
        "VPN connection failure"
    )

    assert result["request_status"] == "completed"

    assert result["request_id"] == first["request_id"]

    assert result["topic_conflict"] is False

    assert result["rejected_message_count"] == 1

    assert result["delegation_count"] == 1

    assert len(calls["ticket_creation"]) == 1

    assert len(calls["ticket_lookup"]) == 0


def test_multiple_topic_conflicts(
    test_environment
):

    graph, calls = test_environment

    first = send_message(
        graph,
        "Create a support ticket"
    )

    send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    result = send_message(
        graph,
        "My VPN password is not working"
    )

    assert result["request_id"] == first["request_id"]

    assert result["topic_conflict"] is True

    assert result["rejected_message_count"] == 2

    assert result["request_status"] == "awaiting_input"

    assert result["delegation_count"] == 0

    assert len(calls["ticket_creation"]) == 0

    assert len(calls["ticket_lookup"]) == 0

    assert len(calls["knowledge_search"]) == 0


def test_cancel_after_completed_lookup(
    test_environment
):

    graph, calls = test_environment

    completed = send_message(
        graph,
        "Check ticket TKT48907D73"
    )

    result = send_message(
        graph,
        "/cancel"
    )

    assert completed["request_status"] == "completed"

    assert result["request_status"] == "completed"

    assert result["request_id"] != completed["request_id"]

    assert result["cancelled_at"] is None

    assert "no pending request" in (
        result["final_response"].lower()
    )

    assert len(calls["ticket_lookup"]) == 1

    assert len(calls["ticket_creation"]) == 0


def test_cancellation_session_isolation(
    test_environment
):

    graph, calls = test_environment

    first = send_message(
        graph,
        "Create a support ticket",
        thread_id="session-one"
    )

    second = send_message(
        graph,
        "Create a support ticket",
        thread_id="session-two"
    )

    cancelled = send_message(
        graph,
        "/cancel",
        thread_id="session-one"
    )

    continued = send_message(
        graph,
        "EMP1024",
        thread_id="session-two"
    )

    assert cancelled["request_status"] == "cancelled"

    assert cancelled["request_id"] == first["request_id"]

    assert continued["request_id"] == second["request_id"]

    assert continued["request_status"] == "awaiting_input"

    assert continued["employee_id"] == "EMP1024"

    assert cancelled["session_id"] != continued["session_id"]

    assert len(calls["ticket_creation"]) == 0


def test_cancel_execution_path(test_environment):

    graph, calls = test_environment

    pending = send_message(
        graph,
        "Create a support ticket"
    )

    previous_history_length = len(
        pending["execution_history"]
    )

    result = send_message(
        graph,
        "/cancel"
    )

    new_events = result["execution_history"][
        previous_history_length:
    ]

    executed_nodes = [
        event["node"]
        for event in new_events
    ]

    assert executed_nodes == [
        "initialize_request",
        "cancel_request"
    ]

    assert result["request_status"] == "cancelled"

    assert len(calls["ticket_creation"]) == 0

    assert len(calls["ticket_lookup"]) == 0

    assert len(calls["knowledge_search"]) == 0


# ==========================================
# Day 5.1 - Knowledge specialist integration
# ==========================================


def test_knowledge_specialist_metadata(
    test_environment
):

    graph, calls = test_environment

    result = send_message(
        graph,
        "My VPN password is not working"
    )

    assert result["request_status"] == "completed"

    assert result["assigned_agent"] == "knowledge_agent"

    assert result["supervisor_action"] == "delegate"

    tool_result = result["tool_result"]

    assert tool_result["tool"] == "knowledge_search"

    metadata = tool_result["metadata"]

    assert metadata["status"] == "success"

    assert metadata["retrieval_method"] == "keyword"

    assert metadata["result_count"] == 1

    assert metadata["execution_time_ms"] >= 0

    assert len(calls["ticket_creation"]) == 0


def test_knowledge_specialist_no_match(
    test_environment,
    monkeypatch
):

    graph, calls = test_environment

    monkeypatch.setattr(
        nodes_module,
        "knowledge_search",
        lambda query: []
    )

    result = send_message(
        graph,
        "My VPN password is not working"
    )

    assert result["request_status"] == "completed"

    assert result["error"] is None

    assert result["error_code"] is None

    tool_result = result["tool_result"]

    assert tool_result["results"] == []

    assert tool_result["metadata"]["status"] == "no_match"

    assert tool_result["metadata"]["result_count"] == 0

    assert len(calls["ticket_creation"]) == 0


def test_knowledge_specialist_failure(
    test_environment,
    monkeypatch
):

    graph, calls = test_environment

    def failing_search(query):

        raise RuntimeError(
            "Simulated retrieval failure"
        )

    monkeypatch.setattr(
        nodes_module,
        "knowledge_search",
        failing_search
    )

    result = send_message(
        graph,
        "My VPN password is not working"
    )

    assert result["request_status"] == "failed"

    assert result["error_code"] == (
        "KNOWLEDGE_RETRIEVAL_FAILED"
    )

    assert result["tool_result"]["metadata"]["status"] == (
        "failed"
    )

    assert result["pending_intent"] is None

    assert len(calls["ticket_creation"]) == 0

    assert len(calls["ticket_lookup"]) == 0
