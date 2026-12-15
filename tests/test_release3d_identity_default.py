"""Authenticated ticket owner defaults without changing ownership policy."""
from unittest.mock import Mock
import pytest
from app.graph import decision
from app.security.identity import Principal, principal, allowed

@pytest.mark.parametrize('role', ['employee', 'support', 'admin'])
@pytest.mark.parametrize('issue', ['Laptop battery failure', None])
def test_authenticated_default(monkeypatch, role, issue):
    model = Mock()
    model.invoke.return_value = decision.IntentDecision(intent='ticket_creation', issue=issue)
    monkeypatch.setattr(decision, 'get_decision_model', lambda: model)
    monkeypatch.setattr(decision, 'get_active_provider', lambda: 'openai')
    token = principal.set(Principal('EMP1024', role))
    try:
        result = decision.decision_node({'query': 'Create ticket', 'employee_id': 'EMP9999'})
        assert result['employee_id'] == 'EMP1024'
        assert result['missing_fields'] == ([] if issue else ['issue'])
        assert allowed(result['employee_id'])
    finally:
        principal.reset(token)

@pytest.mark.parametrize('role', ['employee', 'admin'])
def test_explicit_other_owner_not_silently_rewritten(monkeypatch, role):
    model = Mock()
    model.invoke.return_value = decision.IntentDecision(intent='ticket_creation', employee_id='EMP1025', issue='Laptop failure')
    monkeypatch.setattr(decision, 'get_decision_model', lambda: model)
    monkeypatch.setattr(decision, 'get_active_provider', lambda: 'openai')
    token = principal.set(Principal('EMP1024', role))
    try:
        result = decision.decision_node({'query': 'Create ticket for EMP1025'})
        assert result['employee_id'] == 'EMP1025'
        assert not allowed(result['employee_id'])
    finally:
        principal.reset(token)

def test_separate_principals_and_cli(monkeypatch):
    model = Mock()
    model.invoke.return_value = decision.IntentDecision(intent='ticket_creation', issue='Laptop failure')
    monkeypatch.setattr(decision, 'get_decision_model', lambda: model)
    monkeypatch.setattr(decision, 'get_active_provider', lambda: 'openai')
    for owner in ('EMP1024', 'EMP1025', None):
        token = principal.set(Principal(owner, 'employee') if owner else None)
        try:
            result = decision.decision_node({'query': 'Create ticket'})
            assert result['employee_id'] == owner
            assert result['missing_fields'] == ([] if owner else ['employee_id'])
        finally:
            principal.reset(token)
