"""HTTP acceptance against the real API and secure session store; graph mocked."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient
from app.api.main import create_app
from app.application.session_service import ConversationService
from app.security.identity import SecureStore


@pytest.fixture
def secured(tmp_path):
    store = SecureStore(tmp_path / 'acceptance.db')
    store.provision('EMP1024', 'employee', 'SyntheticPassword123!')
    store.provision('EMP1025', 'support', 'SyntheticPassword456!')
    graph = Mock()
    graph.get_state.return_value = SimpleNamespace(values={})
    execute = Mock(return_value={})
    with TestClient(create_app(ConversationService(graph, store, execute))) as client:
        a = store.login('EMP1024', 'SyntheticPassword123!')
        b = store.login('EMP1025', 'SyntheticPassword456!')
        yield client, a, b, graph, execute


def test_cross_session_mutation_denied(secured):
    client, a, b, graph, execute = secured
    response = client.post(f'/api/v1/sessions/{b[0]}/messages',
                           headers={'X-Session-Token': a[1]}, json={'message': 'Create ticket'})
    assert response.status_code == 404
    execute.assert_not_called()
    graph.get_state.assert_not_called()


def test_employee_approval_denied_at_api(secured):
    client, a, _, graph, execute = secured
    response = client.post(f'/api/v1/sessions/{a[0]}/approvals/APR-1/approve',
                           headers={'X-Session-Token': a[1]})
    assert response.status_code == 403
    execute.assert_not_called()
    graph.get_state.assert_not_called()


def test_logout_blocks_read_and_write(secured):
    client, a, b, graph, execute = secured
    url = f'/api/v1/sessions/{a[0]}'
    headers = {'X-Session-Token': a[1]}
    assert client.get(url + '/identity', headers=headers).status_code == 200
    assert client.post(url + '/logout', headers=headers).status_code == 200
    assert client.get(url, headers=headers).status_code == 404
    assert client.post(url + '/messages', headers=headers, json={'message': 'Hello'}).status_code == 404
    assert client.get(f'/api/v1/sessions/{b[0]}/identity', headers={'X-Session-Token': b[1]}).status_code == 200
    execute.assert_not_called()
    graph.get_state.assert_not_called()


def test_non_admin_analytics_denied(secured):
    client, a, b, _, _ = secured
    for sid, token in (a, b):
        assert client.get(f'/api/v1/sessions/{sid}/analytics', headers={'X-Session-Token': token}).status_code == 403
