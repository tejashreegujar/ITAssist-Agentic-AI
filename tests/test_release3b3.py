import logging
from unittest.mock import Mock
import pytest
from app.graph import decision as module
from app.llm import model_factory
from app.llm.error_classifier import LLMProviderConfigurationError, LLMCredentialConfigurationError

@pytest.fixture
def state():
    return dict(request_id='REQ-TEST-3B3', query='Create a VPN support ticket', request_messages=['Create a VPN support ticket'], pending_intent=None, employee_id=None, ticket_id=None, issue=None, missing_fields=[], topic_conflict=False)

@pytest.fixture
def model(monkeypatch):
    model = Mock()
    monkeypatch.setattr(module, 'get_active_provider', lambda: 'openai')
    monkeypatch.setattr(module, 'get_decision_model', lambda: model)
    return model

@pytest.mark.parametrize('exc,code', [(TimeoutError('SECRET_TIMEOUT'), 'LLM_TIMEOUT_ERROR'), (ConnectionError('SECRET_CONNECTION'), 'LLM_CONNECTION_ERROR'), (RuntimeError('SECRET_INTERNAL'), 'LLM_UNEXPECTED_ERROR')])
def test_failure(state, model, caplog, exc, code):
    model.invoke.side_effect = exc
    with caplog.at_level(logging.ERROR):
        result = module.decision_node(state)
    assert result == dict(intent='clarification', error='Intent classification failed.', error_code='DECISION_FAILED', missing_info=None, missing_fields=[])
    assert code in caplog.text and 'REQ-TEST-3B3' in caplog.text and 'model_invocation' in caplog.text
    assert str(exc) not in caplog.text
    assert model.invoke.call_count == 1

@pytest.mark.parametrize('response', [None, {}, 'invalid', []])
def test_invalid(state, model, caplog, response):
    model.invoke.return_value = response
    with caplog.at_level(logging.ERROR):
        result = module.decision_node(state)
    assert result['error_code'] == 'DECISION_FAILED'
    assert 'LLM_STRUCTURED_OUTPUT_ERROR' in caplog.text
    assert 'structured_output_validation' in caplog.text

def test_success(state, model):
    model.invoke.return_value = module.IntentDecision(intent='ticket_creation', employee_id='EMP1024', issue='VPN connection failure', category='VPN', priority='Medium')
    result = module.decision_node(state)
    assert result['intent'] == 'ticket_creation'
    assert result['employee_id'] == 'EMP1024'
    assert result['issue'] == 'VPN connection failure'
    assert result['error'] is None and result['error_code'] is None
    assert result['missing_fields'] == []
    assert model.invoke.call_count == 1

def test_initialization(state, model, monkeypatch, caplog):
    factory = Mock(side_effect=RuntimeError('SECRET_FACTORY'))
    monkeypatch.setattr(module, 'get_decision_model', factory)
    with caplog.at_level(logging.ERROR):
        result = module.decision_node(state)
    assert result['error_code'] == 'DECISION_FAILED'
    assert 'model_initialization' in caplog.text and 'SECRET_FACTORY' not in caplog.text
    assert factory.call_count == 1

def test_invalid_provider(monkeypatch):
    monkeypatch.setenv('LLM_PROVIDER', 'SECRET_INVALID_PROVIDER')
    with pytest.raises(LLMProviderConfigurationError) as exc:
        model_factory.get_active_provider()
    assert 'SECRET_INVALID_PROVIDER' not in str(exc.value)

@pytest.mark.parametrize('provider', ['openai', 'google'])
def test_missing_credentials(monkeypatch, provider):
    for key in ('OPENAI_API_KEY', 'GOOGLE_API_KEY', 'GEMINI_API_KEY'):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(LLMCredentialConfigurationError):
        model_factory.get_chat_model(provider)

def test_explicit_invalid_provider():
    with pytest.raises(LLMProviderConfigurationError):
        model_factory.get_chat_model('invalid')
