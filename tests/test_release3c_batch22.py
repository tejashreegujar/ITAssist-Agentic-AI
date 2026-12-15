from types import SimpleNamespace
import pytest
from app.knowledge.evidence_recovery import recovery_query, recovery_reason
from app.knowledge.independent_hybrid import IndependentHybridRetriever
from app.knowledge.repository import JsonKnowledgeRepository
from app.tools.knowledge_search import knowledge_search

@pytest.mark.parametrize('query,expected', [
    ('My laptop is running very slowly','My laptop is slow'),
    ('How do I connect to the wifi network?', 'How do I connection to the wifi network?'),
    ('Do not connect to wifi with static IP','Do not connection to wifi with static IP'),
    ('connect printer','connect printer'),
    ('slowlyness','slowlyness'),
])
def test_recovery_normalization(query,expected):
    assert recovery_query(query)==expected

@pytest.mark.parametrize('score,runner,lexical,expected', [
    (.374,.122,True,'LEXICAL_SEMANTIC_RECOVERY'),
    (.442,.229,True,'LEXICAL_SEMANTIC_RECOVERY'),
    (.29,.01,True,'RECOVERY_BELOW_FLOOR'),
    (.44,.40,True,'RECOVERY_AMBIGUOUS'),
    (.44,.44,True,'RECOVERY_AMBIGUOUS'),
    (.44,.1,False,'RECOVERY_NO_LEXICAL_EVIDENCE'),
    (float('nan'),.1,True,'INVALID_SCORE'),
])
def test_evidence_policy(score,runner,lexical,expected):
    assert recovery_reason(score,runner,.1,lexical)==expected

@pytest.mark.parametrize('query,aid,score', [
    ('My laptop is running very slowly','KB002',.37395077556),
    ('How do I connect to the wireless network?','KB004',.44244091636),
])
def test_observed_failure_recovery(query,aid,score):
    repo=JsonKnowledgeRepository()
    scores={d.article_id:.12 for d in repo.get_published()}
    scores[aid]=score
    r=IndependentHybridRetriever(knowledge_search,repo,SimpleNamespace(search=lambda q,d:scores),threshold=.5,enhanced=True)
    assert [a['article_id'] for a in r.retrieve(query)]==[aid]
    assert r.last_diagnostics['recovery']['reason']=='LEXICAL_SEMANTIC_RECOVERY'
    assert r.last_diagnostics['candidates'][aid]['score']==score

@pytest.mark.parametrize('query', ['How do I connect to wifi with static IP?', 'My laptop is running very slowly after a broken screen', 'How do I repair my dishwasher?'])
def test_no_unsupported_recovery(query):
    r=IndependentHybridRetriever(knowledge_search,JsonKnowledgeRepository(),SimpleNamespace(search=lambda q,d:{'KB002':.37,'KB004':.44}),threshold=.5,enhanced=True)
    assert r.retrieve(query)==[]

def test_disabled_and_failed_semantics():
    query='My laptop is running very slowly'
    def fail(q,d): raise RuntimeError('test')
    r=IndependentHybridRetriever(knowledge_search,JsonKnowledgeRepository(),SimpleNamespace(search=fail),threshold=.5,enhanced=True)
    assert r.retrieve(query)==[]
    assert r.last_diagnostics['status']=='keyword_fallback'
    r.enhanced=False
    r.index=SimpleNamespace(search=lambda q,d:{'KB002':.374})
    assert r.retrieve(query)==[]
