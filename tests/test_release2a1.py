import pytest
from app.knowledge.runtime import RetrievalRuntime, build_retriever
from scripts.evaluate_retrieval import evaluate
from types import SimpleNamespace

def test_default_isolated():
    assert not RetrievalRuntime.from_env().hybrid

def test_explicit_hybrid(monkeypatch):
    monkeypatch.setenv('ITASSIST_HYBRID_RAG','true')
    monkeypatch.setenv('ITASSIST_SEMANTIC_THRESHOLD','.65')
    r = build_retriever(RetrievalRuntime.from_env(), lambda q: [], repository=SimpleNamespace(get_published=lambda:[]), index=SimpleNamespace(search=lambda q,d:{}))
    assert r.method == 'hybrid' and r.threshold == .65
    assert r.retrieve('mailbox') == []

def test_invalid_threshold():
    with pytest.raises(ValueError):
        RetrievalRuntime(semantic_threshold=1.1)

def test_keyword_contract():
    r = build_retriever(RetrievalRuntime(), lambda q:[{'article_id':'A'}])
    assert r.retrieve('test') == [{'article_id':'A'}]

def test_metrics():
    r = SimpleNamespace(retrieve=lambda q: [{'article_id':'A'}] if q=='yes' else [])
    result = evaluate(r,[('yes',{'A'}),('no',set())])
    assert result['recall_at_3']==result['mrr']==1
    assert result['false_acceptance_rate']==0
