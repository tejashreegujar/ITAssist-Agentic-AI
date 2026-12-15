from pydantic import ValidationError
"""Phase 7.6 C.9: 40 service-layer approval integration cases."""
from unittest.mock import Mock

import pytest

from app.database import db
from app.approvals.contracts import ApprovalStatus, ApprovalAction, ApprovalCommand
from app.database.approval_repository import ApprovalRepository, ApprovalConflictError, ApprovalOwnershipError
from app.tickets.approval_service import TicketApprovalService, ApprovalContextError
from app.tickets.contracts import TicketRequest, TicketOperation, TicketResultStatus
from app.tickets.service import TicketService
from app.agents.ticket_agent import TicketAgent


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DATABASE_PATH', tmp_path / 'approval_integration.db')
    db.initialize_database()


def counts():
    with db.get_connection() as connection:
        return tuple(connection.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                     for table in ('approval_requests', 'approval_audit_log', 'tickets'))


def payload(**changes):
    return dict(request_id='REQ-C9-001', session_id='SESSION-C9-001',
                employee_id='EMP1024', issue='Unable to connect to VPN',
                category='VPN', priority='Medium', duplicate_detected=True,
                match_type='similarity', existing_ticket_id='TKT48907D73',
                similarity_score=0.95) | changes


def request(**changes):
    return TicketRequest(**(dict(request_id='REQ-C9-001', session_id='SESSION-C9-001',
                                 employee_id='EMP1024', issue='Unable to connect to VPN',
                                 operation=TicketOperation.CREATE) | changes))


def ticket():
    return dict(ticket_id='TKT48907D73', employee_id='EMP1024', issue='VPN connection failure',
                category='VPN', priority='High', status='Open')


def similar(**changes):
    return dict(success=False, created=False, message='Similar ticket detected.',
                ticket=ticket(), duplicate_detected=True, match_type='similarity',
                similarity_score=0.95, confirmation_required=True,
                error_code='DUPLICATE_CONFIRMATION_REQUIRED') | changes


def service(raw=None, **kwargs):
    return TicketService(creation_tool=Mock(return_value=similar() if raw is None else raw),
                         enable_idempotency=True, **kwargs)


# Group A: 15 orchestration cases.
def test_register_pending():
    approval = TicketApprovalService().register_duplicate_approval(**payload())
    assert approval.status == ApprovalStatus.PENDING
    assert approval.approval_id.startswith('APR-')
    assert counts() == (1, 1, 0)


def test_register_payload():
    approval = TicketApprovalService().register_duplicate_approval(**payload())
    for field in ('request_id', 'session_id', 'employee_id', 'issue', 'category',
                  'priority', 'existing_ticket_id', 'similarity_score'):
        assert getattr(approval, field) == payload()[field]


def test_register_expiration():
    approval = TicketApprovalService().register_duplicate_approval(**payload())
    assert (approval.expires_at - approval.created_at).total_seconds() == 1800


def test_register_replay():
    svc = TicketApprovalService()
    first = svc.register_duplicate_approval(**payload())
    second = svc.register_duplicate_approval(**payload())
    assert first == second
    assert counts() == (1, 1, 0)


@pytest.mark.parametrize('changes', [
    {'match_type': 'exact', 'similarity_score': 1.0},
    {'match_type': 'none', 'duplicate_detected': False, 'existing_ticket_id': None, 'similarity_score': 0},
    {'session_id': ''},
    {'session_id': '   '},
    {'existing_ticket_id': ''},
    {'similarity_score': 0},
    {'similarity_score': 1.1},
    {'duplicate_detected': False},
], ids=['exact', 'no-duplicate', 'empty-session', 'blank-session', 'missing-ticket',
        'zero-score', 'out-of-range', 'inconsistent-flag'])
def test_register_invalid_context(changes):
    with pytest.raises(ValidationError if changes.get('similarity_score') == 1.1 else ApprovalContextError):
        TicketApprovalService().register_duplicate_approval(**payload(**changes))
    assert counts() == (0, 0, 0)


@pytest.mark.parametrize('changes', [
    {'issue': 'VPN connection is failing'},
    {'session_id': 'SESSION-OTHER'},
    {'similarity_score': 0.99},
], ids=['issue', 'session', 'score'])
def test_register_conflicting_payload(changes):
    svc = TicketApprovalService()
    svc.register_duplicate_approval(**payload())
    with pytest.raises((ApprovalConflictError, ApprovalOwnershipError)):
        svc.register_duplicate_approval(**payload(**changes))
    assert counts() == (1, 1, 0)


# Group B: 15 TicketService cases.
def test_service_approval_required():
    result = service().execute(request())
    assert result.status == TicketResultStatus.APPROVAL_REQUIRED
    assert result.awaiting_approval and result.approval_required
    assert result.approval_status == ApprovalStatus.PENDING
    assert result.ticket_id is None and not result.created
    assert result.existing_ticket_id == ticket()['ticket_id']
    assert result.similarity_score == 0.95
    assert result.data['approval']['approval_id'] == result.approval_id
    assert counts() == (1, 1, 0)


def test_service_replay():
    svc = service()
    first = svc.execute(request())
    second = svc.execute(request())
    assert first.status == second.status == TicketResultStatus.APPROVAL_REQUIRED
    assert first.approval_id == second.approval_id
    assert first.approval_expires_at == second.approval_expires_at
    assert counts() == (1, 1, 0)


@pytest.mark.parametrize('session', [None, '', '   '])
def test_service_missing_session(session):
    result = service().execute(request(session_id=session))
    assert result.status == TicketResultStatus.INVALID_REQUEST
    assert result.error_code == 'APPROVAL_SESSION_REQUIRED'
    assert not result.created
    assert counts() == (0, 0, 0)


@pytest.mark.parametrize('changes', [
    {'created': True}, {'success': True}, {'duplicate_detected': False},
    {'ticket': {}}, {'similarity_score': float('nan')},
], ids=['created', 'success', 'flag', 'ticket', 'nan'])
def test_service_malformed_duplicate(changes):
    result = service(similar(**changes)).execute(request())
    assert result.status == TicketResultStatus.FAILED
    assert result.error_code == 'INVALID_DUPLICATE_CONTEXT'
    assert not result.created
    assert counts() == (0, 0, 0)


def test_service_exact_duplicate():
    result = service(dict(success=True, created=False, ticket=ticket(), match_type='exact')).execute(request())
    assert result.status == TicketResultStatus.DUPLICATE
    assert not result.approval_required and not result.created
    assert counts() == (0, 0, 0)


def test_service_unique_ticket():
    result = service(dict(success=True, created=True, ticket=ticket())).execute(request())
    assert result.status == TicketResultStatus.SUCCESS
    assert result.created and not result.approval_required
    assert counts() == (0, 0, 0)  # creation tool is simulated


def test_service_idempotency_conflict():
    result = service(dict(success=False, created=False, error_code='IDEMPOTENCY_CONFLICT')).execute(request())
    assert result.status == TicketResultStatus.INVALID_REQUEST
    assert result.error_code == 'IDEMPOTENCY_CONFLICT'
    assert counts() == (0, 0, 0)


def test_service_idempotency_disabled():
    svc = TicketService(creation_tool=Mock(return_value=similar()), enable_idempotency=False)
    result = svc.execute(request())
    assert result.status == TicketResultStatus.INVALID_REQUEST
    assert result.error_code == 'APPROVAL_IDEMPOTENCY_REQUIRED'
    assert counts() == (0, 0, 0)


def test_service_replay_metadata():
    result = service(similar(idempotency_replayed=True)).execute(request())
    assert result.awaiting_approval
    assert result.idempotency_replayed is True


# Group C: 5 TicketAgent cases.
@pytest.mark.parametrize('session', ['SESSION-C9-001', ' SESSION-C9-001 ', None, ''],
                         ids=['valid', 'trimmed', 'missing', 'empty'])
def test_agent_session_propagation(session):
    svc = service()
    result = TicketAgent(service=svc).execute(request_id='REQ-C9-001', operation=TicketOperation.CREATE,
                                               employee_id='EMP1024', issue='Unable to connect to VPN',
                                               session_id=session)
    if session and session.strip():
        assert result.awaiting_approval
        assert result.data['approval']['session_id'] == session.strip()
        assert counts() == (1, 1, 0)
    else:
        assert result.error_code == 'APPROVAL_SESSION_REQUIRED'
        assert counts() == (0, 0, 0)


def test_agent_legacy_creation_without_session():
    svc = service(dict(success=True, created=True, ticket=ticket()))
    result = TicketAgent(service=svc).execute('REQ-C9-001', TicketOperation.CREATE,
                                               employee_id='EMP1024', issue='VPN connection failure')
    assert result.status == TicketResultStatus.SUCCESS
    assert result.created and not result.approval_required


# Group D: 5 persistence and failure cases.
def test_persistence_across_service_instances():
    first = service().execute(request())
    db.initialize_database()
    second = service().execute(request())
    assert first.awaiting_approval and second.awaiting_approval
    assert first.approval_id == second.approval_id
    assert counts() == (1, 1, 0)


def test_service_cross_session_conflict():
    svc = service()
    assert svc.execute(request()).awaiting_approval
    result = svc.execute(request(session_id='SESSION-OTHER'))
    assert result.status == TicketResultStatus.INVALID_REQUEST
    assert result.error_code == 'APPROVAL_CONFLICT'
    assert result.approval_id is None and not result.data
    assert counts() == (1, 1, 0)


def test_service_registration_failure_and_retry():
    approval_service = Mock(spec=TicketApprovalService)
    real = TicketApprovalService()
    attempts = iter([False, True])
    def register(**kwargs):
        if not next(attempts):
            raise RuntimeError('database unavailable')
        return real.register_duplicate_approval(**kwargs)
    approval_service.register_duplicate_approval.side_effect = register
    svc = service(approval_service=approval_service)
    first = svc.execute(request())
    assert first.status == TicketResultStatus.FAILED
    assert first.error_code == 'APPROVAL_REGISTRATION_FAILED'
    assert counts() == (0, 0, 0)
    assert svc.execute(request()).awaiting_approval
    assert counts() == (1, 1, 0)


@pytest.mark.parametrize('action,status', [(ApprovalAction.APPROVE, ApprovalStatus.APPROVED),
                                           (ApprovalAction.REJECT, ApprovalStatus.REJECTED)])
def test_terminal_approval_replay(action, status):
    svc = service()
    first = svc.execute(request())
    assert first.awaiting_approval
    ApprovalRepository().apply_decision(ApprovalCommand(approval_id=first.approval_id,
        action=action, actor_id='EMP1024'), session_id='SESSION-C9-001')
    result = svc.execute(request())
    assert result.status == TicketResultStatus.DUPLICATE
    assert result.approval_status == status
    assert result.error_code == 'APPROVAL_ALREADY_DECIDED'
    assert not result.created and not result.awaiting_approval
    assert counts() == (1, 2, 0)
