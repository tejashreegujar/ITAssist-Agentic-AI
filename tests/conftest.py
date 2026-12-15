"""Deterministic defaults; hybrid tests opt in explicitly."""
import pytest

@pytest.fixture(autouse=True)
def isolate_retrieval_environment(monkeypatch):
    monkeypatch.setenv('ITASSIST_HYBRID_RAG', 'false')
    monkeypatch.delenv('ITASSIST_SEMANTIC_THRESHOLD', raising=False)
    monkeypatch.delenv('ITASSIST_ENHANCED_RAG', raising=False)
    monkeypatch.delenv('ITASSIST_SEMANTIC_MARGIN', raising=False)

@pytest.fixture(autouse=True)
def explicit_local_test_execution():
    from app.security.identity import local_execution
    with local_execution():
        yield
