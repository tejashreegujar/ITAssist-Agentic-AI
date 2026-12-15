import logging
from unittest.mock import Mock

import httpx
import openai
import pytest
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from app.graph import decision, workflow, nodes

SECRET = 'SYNTHETIC_SECRET_FAULT_INJECTION'


def provider_error(cls, status):
    request = httpx.Request('POST', 'https://example.invalid')
    return cls(SECRET, response=httpx.Response(status, request=request), body=None)


@pytest.fixture
def harness(monkeypatch):
    model = Mock()
    monkeypatch.setattr(decision, 'get_active_provider', lambda: 'openai')
    monkeypatch.setattr(decision, 'get_decision_model', lambda: model)
    guards = {}
    for name in ('knowledge_search_node', 'ticket_lookup_node', 'ticket_creation_node'):
        guard = Mock(side_effect=AssertionError(f'Unexpected business node: {name}'))
        monkeypatch.setattr(workflow, name, guard)
        guards[name] = guard
    response_model = Mock(side_effect=AssertionError('Unexpected response LLM'))
    monkeypatch.setattr(nodes, 'get_chat_model', response_model)
    graph = workflow.build_graph(checkpointer=InMemorySaver())
    def send(message):
        return graph.invoke({'messages': [HumanMessage(content=message)]},
                            config={'configurable': {'thread_id': 'fault-test'}})
    return model, guards, response_model, send


@pytest.mark.parametrize('failure,code,stage', [
    (TimeoutError(SECRET), 'LLM_TIMEOUT_ERROR', 'model_invocation'),
    (ConnectionError(SECRET), 'LLM_CONNECTION_ERROR', 'model_invocation'),
    (provider_error(openai.AuthenticationError, 401), 'LLM_AUTHENTICATION_ERROR', 'model_invocation'),
    (provider_error(openai.RateLimitError, 429), 'LLM_RATE_LIMIT_ERROR', 'model_invocation'),
    (provider_error(openai.InternalServerError, 503), 'LLM_PROVIDER_UNAVAILABLE', 'model_invocation'),
    (RuntimeError(SECRET), 'LLM_UNEXPECTED_ERROR', 'model_invocation'),
    (None, 'LLM_STRUCTURED_OUTPUT_ERROR', 'structured_output_validation'),
], ids=['timeout','connection','authentication','rate-limit','unavailable','unexpected','invalid-output'])
def test_graph_failure(harness, caplog, failure, code, stage):
    model, guards, response_model, send = harness
    if failure is None:
        model.invoke.return_value = {'invalid': SECRET}
    else:
        model.invoke.side_effect = failure
    with caplog.at_level(logging.ERROR):
        result = send('Create a support ticket for EMP1024. VPN connection failure.')
    assert result['request_status'] == 'failed'
    assert result['error_code'] == 'DECISION_FAILED'
    assert result['supervisor_action'] == 'reject'
    assert result['supervisor_route'] == 'response'
    assert result['pending_intent'] is None
    assert result['delegation_count'] == 0
    assert result['tool_result'] is None
    assert not result.get('approval_id')
    assert not result.get('approval_required')
    assert result['request_completed_at']
    assert [e['node'] for e in result['execution_history']] == [
        'initialize_request', 'decision', 'supervisor', 'response', 'finalize_request']
    assert all(e['request_id'] == result['request_id'] for e in result['execution_history'])
    assert result['execution_history'][-1]['status'] == 'failed'
    assert code in caplog.text and stage in caplog.text
    assert result['request_id'] in caplog.text
    assert SECRET not in caplog.text
    assert SECRET not in repr(result)
    assert 'could not complete your request' in result['final_response'].lower()
    model.invoke.assert_called_once()
    response_model.assert_not_called()
    for guard in guards.values():
        guard.assert_not_called()


def test_recovery_same_session(harness):
    model, guards, response_model, send = harness
    model.invoke.side_effect = [TimeoutError(SECRET), decision.IntentDecision(intent='clarification')]
    failed = send('Create a support ticket for EMP1024. VPN connection failure.')
    recovered = send('Hello')
    assert failed['request_status'] == 'failed'
    assert recovered['request_status'] == 'completed'
    assert recovered['session_id'] == failed['session_id']
    assert recovered['request_id'] != failed['request_id']
    assert recovered['error'] is None and recovered['error_code'] is None
    assert recovered['pending_intent'] is None
    assert recovered['employee_id'] is None and recovered['issue'] is None
    assert recovered['tool_result'] is None
    assert model.invoke.call_count == 2
    response_model.assert_not_called()
    for guard in guards.values():
        guard.assert_not_called()
