import pytest
from fastapi import HTTPException
from app.reliability.receipts import Receipts
from app.reliability.rate_limit import LoginLimit
from app.api.main import Turn,create_app
from app.application.session_service import SessionStore,ConversationService
from fastapi.testclient import TestClient
from types import SimpleNamespace

def test_replay_restart(tmp_path):
    p=tmp_path/'r.db'; r=Receipts(p)
    assert r.execute('s','k',['a'],lambda:Turn(response='ok')).response=='ok'
    assert Receipts(p).execute('s','k',['a'],lambda:pytest.fail('reexecuted'))['response']=='ok'
    with pytest.raises(HTTPException) as e: r.execute('s','k',['b'],lambda:None)
    assert e.value.status_code==409

def test_uncertain(tmp_path):
    r=Receipts(tmp_path/'r.db')
    def fail(): raise RuntimeError('failure')
    with pytest.raises(RuntimeError): r.execute('s','k',[],fail)
    with pytest.raises(HTTPException): r.execute('s','k',[],lambda:pytest.fail('reexecuted'))

def test_concurrent(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    r=Receipts(tmp_path/'r.db'); entered=Event(); release=Event()
    def work():
        entered.set(); assert release.wait(5); return Turn(response='ok')
    with ThreadPoolExecutor() as pool:
        f=pool.submit(r.execute,'s','k',[],work)
        try:
            assert entered.wait(5)
            with pytest.raises(HTTPException): r.execute('s','k',[],lambda:pytest.fail('duplicate'))
        finally: release.set()
        assert f.result().response=='ok'

def test_rate_limit():
    now=[0]; limit=LoginLimit(2,60,lambda:now[0]); limit.admit();limit.admit()
    with pytest.raises(HTTPException) as e: limit.admit()
    assert e.value.status_code==429
    now[0]=60;limit.admit()

def test_http_replay(tmp_path):
    calls=[]
    class Graph:
        def get_state(self,config): return SimpleNamespace(values={})
    def execute(g,t,q): calls.append(q);return {'final_response':q}
    with TestClient(create_app(ConversationService(Graph(),SessionStore(tmp_path/'s.db'),execute))) as c:
        d=c.post('/api/v1/sessions').json(); url='/api/v1/sessions/'+d['session_id']+'/messages'; h={'X-Session-Token':d['session_token'],'Idempotency-Key':'test'}
        assert c.post(url,headers=h,json={'message':'hello'}).status_code==200
        assert c.post(url,headers=h,json={'message':'hello'}).status_code==200
        assert c.post(url,headers=h,json={'message':'other'}).status_code==409
        assert calls==['hello']
        assert c.post(url,headers=h,json={'message':'','password':'secret'}).json()=={'detail':'Invalid request'}
