from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient
from app.api.main import create_app
from app.application.session_service import ConversationService
from app.security.identity import SecureStore, Principal, principal
from app.database import approval_repository, ticket_repository

@pytest.mark.parametrize('role', ['employee','support','admin'])
def test_secure_approval_reads(tmp_path, monkeypatch, role):
    store = SecureStore(tmp_path/'sessions.db')
    store.provision('EMP1024',role,'test-password-123')
    store.provision('EMP1025','employee','test-password-456')
    sid, token = store.login('EMP1024','test-password-123')
    other, other_token = store.login('EMP1025','test-password-456')
    graph = Mock()
    graph.get_state.return_value = SimpleNamespace(values={'session_id':'SES-INTERNAL'})
    repo = Mock()
    own = SimpleNamespace(employee_id='EMP1024',approval_id='APR-OWN',existing_ticket_id='TKT-OWN',expires_at='2030-01-01',session_id='SES-HISTORICAL')
    foreign = SimpleNamespace(employee_id='EMP1025',approval_id='APR-OTHER',existing_ticket_id='TKT-OTHER',expires_at='2030-01-01',session_id='SES-FOREIGN')
    repo.list_pending.return_value = [own,foreign]
    repo.get_by_id.side_effect = lambda approval_id,session_id: own if approval_id=='APR-OWN' else foreign
    def get_by_id_for_employee(approval_id, employee_id):
        record = {'APR-OWN': own, 'APR-OTHER': foreign}.get(approval_id)
        if record is None or record.employee_id != employee_id:
            return None
        return record

    repo.get_by_id_for_employee.side_effect = get_by_id_for_employee
    repo.get_audit_history.return_value = []
    monkeypatch.setattr(approval_repository,'ApprovalRepository',lambda:repo)
    with TestClient(create_app(ConversationService(graph,store))) as client:
        url = '/api/v1/sessions/'+sid
        headers = {'X-Session-Token':token}
        assert client.get(url+'/approvals',headers=headers).json()==[{'approval_id':'APR-OWN','existing_ticket_id':'TKT-OWN','expires_at':'2030-01-01'}]
        assert client.get(url+'/approvals/APR-OTHER/audit',headers=headers).status_code==404
        repo.get_audit_history.assert_not_called()
        assert client.get(url+'/approvals/APR-OWN/audit',headers=headers).status_code==200
        repo.get_audit_history.assert_called_once_with(
            approval_id='APR-OWN', session_id='SES-HISTORICAL'
        )
        assert client.get(url+'/approvals/APR-INVALID/audit',headers=headers).status_code==404
        assert client.get(url+'/approvals/APR-OWN/audit',headers={'X-Session-Token':other_token}).status_code==404
        assert client.get('/api/v1/sessions/'+other+'/approvals/APR-OWN/audit',headers={'X-Session-Token':other_token}).status_code==404
        assert repo.get_audit_history.call_count == 1

        # Defense in depth: reject a foreign record even if the repository
        # incorrectly returns it from its employee-scoped lookup.
        repo.get_by_id_for_employee.side_effect = None
        repo.get_by_id_for_employee.return_value = foreign
        assert client.get(url+'/approvals/APR-OTHER/audit',headers=headers).status_code==404
        assert repo.get_audit_history.call_count == 1
        assert client.get(url+'/approvals',headers={'X-Session-Token':other_token}).status_code==404
        assert client.get('/api/v1/sessions/'+other,headers=headers).status_code==404

@pytest.mark.parametrize('role',['employee','support','admin'])
def test_repository_scope(monkeypatch,role):
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = None
    context = Mock()
    context.__enter__ = Mock(return_value=connection)
    context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(ticket_repository,'get_connection',lambda:context)
    token = principal.set(Principal('EMP1024',role))
    try:
        assert ticket_repository.get_employee_tickets('EMP1025')==[]
        connection.execute.assert_not_called()
        assert ticket_repository.get_ticket('TKT-OTHER') is None
        sql, params = connection.execute.call_args.args
        assert 'AND employee_id = ?' in sql
        assert params==('TKT-OTHER','EMP1024')
    finally:
        principal.reset(token)