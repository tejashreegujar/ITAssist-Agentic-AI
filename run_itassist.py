
import os
from app.observability.logging_config import configure_logging
from app.observability.contracts import Component

from uuid import uuid4
from pathlib import Path

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.graph.workflow import build_graph
from app.application.conversation_service import execute_turn
from app.security.identity import local_execution
from app.database.db import initialize_database

from app.llm.model_factory import (
    get_active_provider,
    get_chat_model
)


PROJECT_ROOT = Path(__file__).resolve().parent

CHECKPOINT_DB = (
    PROJECT_ROOT
    / "data"
    / "itassist_checkpoints.db"
)




def generate_thread_id():

    return f"itassist-{uuid4().hex}"


def print_request_details(result):

    print("\n------------------------------------")

    print("Session ID:", result.get("session_id"))
    print("Request ID:", result.get("request_id"))
    print("Intent:", result.get("intent"))
    print("Request Status:", result.get("request_status"))
    print("Pending Intent:", result.get("pending_intent"))
    print("Missing Fields:", result.get("missing_fields", []))
    print("Error Code:", result.get("error_code"))
    print("Approval ID:", result.get("approval_id"))
    print("Approval Status:", result.get("approval_status"))

    print("Assigned Agent:", result.get("assigned_agent"))
    print("Supervisor Action:", result.get("supervisor_action"))
    print("Supervisor Route:", result.get("supervisor_route"))
    print("Supervisor Reason:", result.get("supervisor_reason"))
    print("Delegation Count:", result.get("delegation_count", 0))

    print("Topic Conflict:", result.get("topic_conflict", False))
    print("Rejected Message Count:", result.get("rejected_message_count", 0))
    print("Cancellation Reason:", result.get("cancellation_reason"))
    print("Cancelled At:", result.get("cancelled_at"))

    # Knowledge retrieval diagnostics
    tool_result = result.get("tool_result") or {}

    if tool_result.get("tool") == "knowledge_search":

        metadata = tool_result.get("metadata") or {}

        print("Knowledge Status:", metadata.get("status"))
        print("Retrieval Method:", metadata.get("retrieval_method"))
        print("Knowledge Result Count:", metadata.get("result_count"))
        print("Retrieval Time (ms):", metadata.get("execution_time_ms"))

        articles = tool_result.get("results") or []

        for index, article in enumerate(articles, start=1):

            print(f"\nKnowledge Result #{index}")

            print("Article ID:", article.get("article_id"))
            print("Article Title:", article.get("title"))
            print("Relevance Score:", article.get("relevance_score"))
            print("Query Coverage:", article.get("query_coverage"))
            print("Matched Terms:", article.get("matched_terms", []))
            print("Unmatched Terms:", article.get("unmatched_terms", []))
            print("Document Version:", article.get("version"))
            print("Document Source:", article.get("source"))

    print("------------------------------------")

def main():

    configure_logging(Component.CLI)

    initialize_database()
    provider = get_active_provider()

    # Validate the selected provider configuration.
    # This does not invoke the remote model.

    get_chat_model()

    CHECKPOINT_DB.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    thread_id = (
        os.getenv("ITASSIST_THREAD_ID")
        or generate_thread_id()
    )

    debug_mode = (
        os.getenv("ITASSIST_DEBUG", "false")
        .strip()
        .lower()
        == "true"
    )

    print("\n====================================")
    print("       ITAssist AI Support")
    print("====================================")

    print(f"Active LLM Provider: {provider}")
    print(f"Conversation thread: {thread_id}")

    print("Type 'exit' to quit.")
    print("Type '/new' to start a new conversation.")
    print("Type '/cancel' to cancel a pending request.")

    print("Type '/debug' to toggle state details.")
    print("Approval commands: /approvals, /approve APR-ID, /reject APR-ID")

    with SqliteSaver.from_conn_string(
        str(CHECKPOINT_DB)
    ) as checkpointer:

        checkpointer.setup()

        graph = build_graph(
            checkpointer=checkpointer
        )

        while True:

            query = input("\nYou: ").strip()

            if not query:
                continue

            if query.lower() == "exit":

                print("ITAssist: Goodbye!")
                break

            if query.lower() == "/new":

                thread_id = generate_thread_id()
                print(f"Conversation thread: {thread_id}")

                print(
                    "ITAssist: Started a new conversation."
                )

                continue

            if query.lower() == "/debug":

                debug_mode = not debug_mode

                print(
                    "Debug mode:",
                    "ON" if debug_mode else "OFF"
                )

                continue

            try:

                with local_execution():
                    result = execute_turn(graph, thread_id, query)

                print(
                    "\nITAssist:",
                    result.get(
                        "final_response"
                    ) or "No response is available."
                )

                if debug_mode:

                    print_request_details(result)

            except Exception as exc:

                print(
                    "\nITAssist: Unable to process "
                    "your request."
                )

                print(
                    "Error type:",
                    type(exc).__name__
                )

                print(
                    "Please verify the operation status "
                    "before retrying."
                )


if __name__ == "__main__":
    main()
