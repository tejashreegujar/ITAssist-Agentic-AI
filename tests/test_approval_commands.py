from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from app.approvals.command_service import handle_command
from app.approvals.contracts import ApprovalStatus

@pytest.fixture
def state():
    return dict(session_id='SES-1', request_id='REQ-1', approval_id='APR-1', approval_status='pending', approval_required=True, request_status='awaiting_approval')

@pytest.fixture
def repo():
    r = Mock()
    r.get_by_id.return_value = SimpleNamespace(request_id='REQ-1', status=ApprovalStatus.PENDING, employee_id='EMP1024')
    return r

@pytest.mark.parametrize('command,status', [('/approve APR-1', ApprovalStatus.APPROVED), ('/reject APR-1', ApprovalStatus.REJECTED), ('/cancel', ApprovalStatus.CANCELLED)])
def test_decision(state, repo, command, status):
    repo.apply_decision.return_value = SimpleNamespace(status=status, decided_at=datetime.now(timezone.utc))
    outcome = handle_command(command, state, repo)
    assert outcome.updates['approval_status'] == status.value
    assert outcome.updates['request_status'] == ('awaiting_approval' if status == ApprovalStatus.APPROVED else 'cancelled' if status == ApprovalStatus.CANCELLED else 'completed')
    assert repo.apply_decision.call_args.kwargs['session_id'] == 'SES-1'
    assert repo.apply_decision.call_args.args[0].actor_id == 'LOCAL_CLI'

@pytest.mark.parametrize('query', ['/approve', '/approve APR-2', '/reject APR-1 extra'])
def test_invalid(state, repo, query):
    assert handle_command(query, state, repo).updates is None
    repo.apply_decision.assert_not_called()

def test_wrong_request(state, repo):
    repo.get_by_id.return_value.request_id = 'OTHER'
    assert handle_command('/approve APR-1', state, repo).updates is None
    repo.apply_decision.assert_not_called()

def test_replay(state, repo):
    repo.get_by_id.return_value.status = ApprovalStatus.APPROVED
    assert handle_command('/approve APR-1', state, repo).updates['approval_status'] == 'approved'
    repo.apply_decision.assert_not_called()

def test_approved_block(state, repo):
    state['approval_status'] = 'approved'
    assert 'not yet available' in handle_command('Create ticket', state, repo).message

def test_normal():
    assert handle_command('Create ticket', {}) is None
    assert handle_command('/cancel', {}) is None

def test_list(state, repo):
    repo.list_pending.return_value = [SimpleNamespace(approval_id='APR-1', existing_ticket_id='TKT-1', expires_at=datetime.now(timezone.utc)+timedelta(minutes=30),employee_id="EMP1024")]
    assert 'APR-1' in handle_command('/approvals', state, repo).message
    repo.list_pending.assert_called_once_with(session_id='SES-1')
