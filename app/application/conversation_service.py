"""Shared graph execution boundary; transport-independent."""
from app.observability.tracing import span
from app.observability.contracts import Event

def execute_turn(graph, thread_id, query):
    with span(Event.TURN) as outcome:
        result = _execute_turn(graph, thread_id, query)
        outcome.request_id = result.get('request_id')
        outcome.status = result.get('request_status') or 'completed'
        return result

def _execute_turn(graph, thread_id, query):
    from app.approvals.command_service import handle_command
    from langchain_core.messages import HumanMessage
    config = {'configurable': {'thread_id': thread_id}}
    outcome = handle_command(query, graph.get_state(config).values)
    if outcome is not None:
        if outcome.updates is not None:
            graph.update_state(config, outcome.updates, as_node='finalize_request')
        return {**graph.get_state(config).values, 'final_response': outcome.message}
    return graph.invoke({'messages': [HumanMessage(content=query)]}, config=config)
