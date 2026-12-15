from types import SimpleNamespace
from app.knowledge.vector_index import VectorIndex, chunks
from app.knowledge.independent_hybrid import IndependentHybridRetriever
from app.knowledge.document import KnowledgeDocument
from app.approvals.recovery import recover_approval
from tests.test_batch123 import approved

class Encoder:
    def __init__(self): self.calls=[]
    def encode(self,texts,**kwargs):
        self.calls.append(list(texts))
        return [[1,0] if 'mail' in t.lower() or t=='inbox' else [0,1] for t in texts]

def test_independent_and_persistent(tmp_path):
    doc=KnowledgeDocument(article_id='KB1',title='Mail',category='Email',content='Reset mail access',source='test',status='published')
    repo=SimpleNamespace(get_published=lambda:[doc])
    enc=Encoder(); path=tmp_path/'vectors.db'
    r=IndependentHybridRetriever(lambda _:[],repo,VectorIndex(path,enc))
    assert r.retrieve('inbox')[0]['article_id']=='KB1'
    assert len(enc.calls)==2
    enc2=Encoder()
    r=IndependentHybridRetriever(lambda _:[],repo,VectorIndex(path,enc2))
    assert r.retrieve('inbox')[0]['article_id']=='KB1'
    assert len(enc2.calls)==1
    doc.content='Changed mail instructions'
    assert r.retrieve('inbox')
    assert len(enc2.calls)==3
    doc.status='archived'
    repo.get_published=lambda:[]
    assert r.retrieve('inbox')==[]

def test_chunks():
    assert list(chunks('a b c d e',3,1))==['a b c','c d e']

def test_recovery(approved):
    first=recover_approval(**approved)
    assert first['execution']['created']
    assert recover_approval(**approved)==first

def test_fallback():
    class Broken:
        def search(self,*args): raise RuntimeError('offline')
    article={'article_id':'A'}
    r=IndependentHybridRetriever(lambda _:[article],SimpleNamespace(get_published=lambda:[]),Broken())
    assert r.retrieve('vpn')==[article]
