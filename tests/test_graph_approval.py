from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.approvals.contracts import ApprovalStatus
from app.graph.approval_state import (
    ApprovalStateError, empty_approval_state, build_approval_state,
    has_pending_approval, format_pending_approval,
)
from app.graph.nodes import _build_ticket_update, response_node, ticket_creation_node
from app.graph.lifecycle import initialize_request, finalize_request
from app.graph.conversation_control import route_after_initialization, cancel_request_node
from app.graph.workflow import build_graph
from app.tickets.contracts import TicketResult, TicketOperation, TicketResultStatus


@pytest.fixture
def approval_result():
    return TicketResult(
        request_id='REQ-D8-001', operation=TicketOperation.CREATE,
        employee_id='EMP1024', status=TicketResultStatus.APPROVAL_REQUIRED,
        message='Approval required.', created=False, duplicate_detected=True,
        approval_required=True, approval_id='APR-D8-001',
        approval_status=ApprovalStatus.PENDING,
        approval_expires_at=datetime.now(timezone.utc)+timedelta(minutes=30),
        existing_ticket_id='TKT48907D73', match_type='similarity', similarity_score=.95,
    )


@pytest.fixture
def pending(approval_result):
    return dict(session_id='SESSION-D8-001', request_id=approval_result.request_id,
                request_status='awaiting_approval', intent='ticket_creation',
                pending_intent='ticket_creation', employee_id='EMP1024',
                issue='Unable to connect to VPN', query='Create another ticket',
                messages=[HumanMessage(content='Create another ticket')],
                **build_approval_state(approval_result))


def test_defaults():
    assert empty_approval_state() == dict(approval_required=False, approval_status='not_required', approval_id=None, approval_expires_at=None, existing_ticket_id=None, similarity_score=0.0, match_type=None)


@pytest.mark.parametrize('changes', [dict(request_status='awaiting_approval'), dict(approval_required=True), dict(approval_status='pending')])
def test_pending_markers(changes):
    assert has_pending_approval({**empty_approval_state(), **changes})


@pytest.mark.parametrize('changes', [dict(approval_id=None), dict(existing_ticket_id=None), dict(similarity_score=0), dict(created=True)])
def test_invalid_context(approval_result, changes):
    with pytest.raises(ApprovalStateError):
        build_approval_state(approval_result.model_copy(update=changes))


def test_adapter_pending(approval_result):
    update = _build_ticket_update(approval_result)
    assert update['error'] is None and update['error_code'] is None
    assert update['approval_id'] == approval_result.approval_id
    assert update['tool_result']['results']['created'] is False


@pytest.mark.parametrize('status', [TicketResultStatus.SUCCESS, TicketResultStatus.DUPLICATE, TicketResultStatus.FAILED])
def test_adapter_normal(status):
    result = TicketResult(request_id='REQ-NORMAL', operation=TicketOperation.CREATE, status=status, message='Result', created=status==TicketResultStatus.SUCCESS)
    update = _build_ticket_update(result)
    assert not update['approval_required']
    assert update['approval_id'] is None
    assert (update['error'] is None) == (status != TicketResultStatus.FAILED)


def test_adapter_invalid(approval_result):
    update = _build_ticket_update(approval_result.model_copy(update={'approval_id': None}))
    assert update['error_code'] == 'INVALID_APPROVAL_STATE'
    assert has_pending_approval(update)


def test_adapter_redacts_approval(approval_result):
    result = approval_result.model_copy(update={'data': {'approval': {'private': 'value'}}})
    assert 'approval' not in _build_ticket_update(result)['tool_result']['results']


def test_adapter_replay(approval_result):
    result = approval_result.model_copy(update={'idempotency_replayed': True})
    assert _build_ticket_update(result)['tool_result']['metadata']['idempotency_replayed'] is True


def test_session_propagation(pending, approval_result):
    with patch('app.graph.nodes.TicketAgent') as agent:
        agent.return_value.execute.return_value = approval_result
        update = ticket_creation_node(pending)
        assert agent.return_value.execute.call_args.kwargs['session_id'] == pending['session_id']
        assert update['approval_required']


def test_initialize_preserves(pending):
    merged = {**pending, **initialize_request(pending)}
    for key in ('request_id','session_id','approval_id','employee_id','issue','approval_expires_at'):
        assert merged[key] == pending[key]


@pytest.mark.parametrize('error', [None, 'Reconciliation required'])
def test_finalize_pending(pending, error):
    update = finalize_request({**pending, 'error': error})
    assert update['request_status'] == 'awaiting_approval'
    assert update['request_completed_at'] is None


@pytest.mark.parametrize('status', ['approved','rejected','expired','cancelled'])
def test_new_request_reset(pending, status):
    update = initialize_request({**pending, 'request_status':'completed', 'approval_required':False, 'approval_status':status})
    assert update['request_id'] != pending['request_id']
    assert all(update[k] == v for k,v in empty_approval_state().items())


def test_finalize_normal():
    assert finalize_request(empty_approval_state())['request_status'] == 'completed'


def test_response_details(pending):
    response = format_pending_approval(pending)
    for value in ('APR-D8-001','TKT48907D73','95.0%','No new ticket has been created'):
        assert value in response


@pytest.mark.parametrize('field', ['approval_id','existing_ticket_id','approval_expires_at'])
def test_response_incomplete(pending, field):
    assert 'could not be recovered' in format_pending_approval({**pending, field:None})


def test_response_no_llm(pending):
    with patch('app.graph.nodes.get_chat_model') as llm, patch('app.graph.nodes.TicketResponseFormatter') as formatter:
        assert response_node(pending)['request_status'] == 'awaiting_approval'
        llm.assert_not_called()
        formatter.assert_not_called()


def test_response_cancel(pending):
    assert 'cancellation is not yet available' in response_node({**pending,'query':'/cancel'})['final_response'].lower()


@pytest.mark.parametrize('query', ['Create ticket','Check ticket','Reset VPN','/cancel','/approve','/reject'])
def test_pending_route(pending, query):
    assert route_after_initialization({**pending,'query':query}) == 'response'


def test_direct_cancel(pending):
    assert cancel_request_node(pending)['request_status'] == 'awaiting_approval'


def test_normal_routes():
    assert route_after_initialization({'query':'/cancel'}) == 'cancel_request'
    assert route_after_initialization({'query':'Create ticket'}) == 'decision'


@pytest.fixture
def guarded_graph():
    from contextlib import ExitStack
    with ExitStack() as stack:
        mocks = [stack.enter_context(patch('app.graph.workflow.'+name)) for name in ('decision_node','supervisor_node','ticket_creation_node','ticket_lookup_node','knowledge_search_node')]
        saver = InMemorySaver()
        yield build_graph(checkpointer=saver), saver
        for mock in mocks:
            mock.assert_not_called()


def test_checkpoint_resume(pending, guarded_graph):
    graph, _ = guarded_graph
    config = {'configurable':{'thread_id':'d8-resume'}}
    graph.invoke(pending, config)
    result = graph.invoke({'messages':[HumanMessage(content='Create another ticket')]}, config)
    assert result['approval_id'] == pending['approval_id']
    assert result['request_id'] == pending['request_id']
    assert result['request_status'] == 'awaiting_approval'


def test_checkpoint_snapshot(pending, guarded_graph):
    graph, _ = guarded_graph
    config = {'configurable':{'thread_id':'d8-snapshot'}}
    graph.invoke(pending, config)
    values = graph.get_state(config).values
    assert values['approval_id'] == pending['approval_id']
    assert values['request_completed_at'] is None
