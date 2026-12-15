import pytest
from app.knowledge.retrieval_quality import normalize_query, SemanticPolicy, reciprocal_rank_fusion
from app.knowledge.runtime import RetrievalRuntime, build_retriever
from app.knowledge.document import KnowledgeDocument
from types import SimpleNamespace

@pytest.mark.parametrize('query,expected',[('My mailbox','My email'),('notebook','laptop'),('remote access','remote access'),('mailboxes','mailboxes')])
def test_normalization(query,expected):
    assert normalize_query(query)==expected

@pytest.mark.parametrize('score,runner,reason',[(.6,.2,'SEMANTIC_MARGIN_ACCEPTED'),(.49,.1,'BELOW_THRESHOLD'),(.6,.55,'AMBIGUOUS_CANDIDATE'),(float('nan'),.2,'INVALID_SCORE')])
def test_policy(score,runner,reason):
    assert SemanticPolicy(.5).decide(score,runner)==reason

def test_fusion():
    scores=reciprocal_rank_fusion(['A','B'],['B','C'])
    assert scores['B']>scores['A']>scores['C']

def test_runtime(monkeypatch):
    monkeypatch.setenv('ITASSIST_ENHANCED_RAG','true')
    monkeypatch.setenv('ITASSIST_SEMANTIC_MARGIN','.2')
    settings=RetrievalRuntime.from_env()
    assert settings.enhanced and settings.semantic_margin==.2

def test_enhanced_retrieval():
    docs=[KnowledgeDocument(article_id=a,title='Email',category='Email',content='Email login',source='test',status='published') for a in ['A','B']]
    repo=SimpleNamespace(get_published=lambda:docs)
    index=SimpleNamespace(search=lambda q,d:{'A':.65,'B':.6})
    r=build_retriever(RetrievalRuntime(hybrid=True,enhanced=True,semantic_threshold=.5),lambda q:[],repository=repo,index=index)
    assert r.retrieve('mailbox')==[]
    assert r.last_diagnostics['candidates']['A']['reason']=='AMBIGUOUS_CANDIDATE'
    index.search=lambda q,d:{'A':.65,'B':.2}
    assert r.retrieve('mailbox')[0]['article_id']=='A'
