import pytest
from app.knowledge.query_scope import requires_clarification, CLARIFICATION

MULTI = [
    'How do I connect to wifi and reset my VPN password?',
    'Reset my VPN password; restart my laptop',
    'I cannot access my mailbox and my notebook is slow',
    'Fix Outlook. Also reconnect to wireless',
    'Restart my laptop and then install a printer',
]
SINGLE = [
    'My VPN password is incorrect and not working',
    'How do I verify my email for VPN reset?',
    'Connect my laptop to wifi',
    'Restart my laptop and check laptop disk space',
    'My laptop is slow after connecting to wifi',
    'Check wifi settings and restart the network adapter',
    'How do I repair my dishwasher?',
]

@pytest.mark.parametrize('query', MULTI)
def test_multi(query):
    assert requires_clarification(query)

@pytest.mark.parametrize('query', SINGLE)
def test_single(query):
    assert not requires_clarification(query)

@pytest.mark.parametrize('query', MULTI)
def test_retrieval_short_circuit(query):
    from app.knowledge.retriever import KeywordKnowledgeRetriever
    from app.knowledge.independent_hybrid import IndependentHybridRetriever
    from types import SimpleNamespace
    def forbidden(*args):
        pytest.fail('Search must not run for a multi-intent query')
    assert KeywordKnowledgeRetriever(forbidden).retrieve(query) == []
    for enhanced in (True, False):
        r = IndependentHybridRetriever(forbidden, object(), SimpleNamespace(search=forbidden), enhanced=enhanced)
        assert r.retrieve(query) == []
        assert r.last_diagnostics == {'status':'ok','candidates':{},'scope_reason':'MULTI_INTENT'}

@pytest.mark.parametrize('query', MULTI)
def test_supervisor_clarifies(query):
    from app.agents.supervisor import supervisor_node
    state = dict(intent='knowledge_search', request_status='processing', request_id='REQ-test', query=query, delegation_count=0)
    result = supervisor_node(state)
    assert result['supervisor_route'] == 'response'
    assert result['assigned_agent'] == 'clarification_handler'
    assert result['missing_info'] == CLARIFICATION
    assert 'delegation_count' not in result


def test_existing_benchmark_scope():
    import json
    from pathlib import Path
    rows = json.loads((Path(__file__).parent/'fixtures/retrieval_benchmark.json').read_text(encoding='utf-8'))
    assert all(not requires_clarification(row['query']) for row in rows)
