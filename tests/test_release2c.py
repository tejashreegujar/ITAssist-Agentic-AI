import httpx
import pytest
from app.ui.api_client import Client, Session, ApiError

@pytest.fixture
def session():
    return Session(session_id='SES-'+'a'*32,session_token='private-token')

def test_create():
    def handler(r):
        assert r.method=='POST' and r.url.path=='/api/v1/sessions'
        return httpx.Response(201,json={'session_id':'SES-'+'a'*32,'session_token':'secret'})
    assert Client(httpx.MockTransport(handler)).create().session_token.get_secret_value()=='secret'

@pytest.mark.parametrize('operation,method,suffix', [('state','GET',''),('pending','GET','/approvals'),('message','POST','/messages'),('decide','POST','/approvals/APR-X/approve'),('audit','GET','/approvals/APR-X/audit'),('details','GET','/diagnostics')])
def test_routes(session,operation,method,suffix):
    def handler(r):
        assert r.method==method and r.url.path==Client.path(session)+suffix
        assert r.headers['X-Session-Token']=='private-token'
        return httpx.Response(200,json=[] if operation in ('pending','audit') else {})
    c=Client(httpx.MockTransport(handler))
    args={'message':['VPN'],'decide':['APR-X','approve'],'audit':['APR-X'],'details':['diagnostics']}.get(operation,[])
    getattr(c,operation)(session,*args)

@pytest.mark.parametrize('status',[404,422,500])
def test_safe_error(session,status):
    c=Client(httpx.MockTransport(lambda r:httpx.Response(status,json={'detail':'private-token'})))
    with pytest.raises(ApiError) as e: c.state(session)
    assert 'private-token' not in str(e.value)

def test_timeout_no_retry(session):
    calls=[]
    def handler(r):
        calls.append(r); raise httpx.ReadTimeout('secret')
    with pytest.raises(ApiError): Client(httpx.MockTransport(handler)).message(session,'VPN')
    assert len(calls)==1

def test_invalid_session():
    with pytest.raises(ApiError): Client.path(Session(session_id='../bad',session_token='secret'))

def test_secret_repr(session):
    assert 'private-token' not in repr(session)

def test_invalid_response(session):
    with pytest.raises(ApiError): Client(httpx.MockTransport(lambda r:httpx.Response(200,json=[]))).state(session)

def test_diagnostics_ownership(tmp_path):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.application.session_service import SessionStore, ConversationService
    from types import SimpleNamespace
    class Graph:
        def get_state(self,config):
            return SimpleNamespace(values={'request_id':'REQ-X','intent':'knowledge_search','tool_result':{'tool':'knowledge_search','metadata':{'execution_time_ms':42},'results':[{'article_id':'KB001','content':'not exposed'}]},'execution_history':[{'request_id':'REQ-Y','node':'old'},{'request_id':'REQ-X','node':'current'}]})
    service=ConversationService(Graph(),SessionStore(tmp_path/'sessions.db'))
    with TestClient(create_app(service)) as c:
        sid,token=service.store.create(); _,other=service.store.create()
        path=f'/api/v1/sessions/{sid}/diagnostics'
        assert c.get(path,headers={'X-Session-Token':other}).status_code==404
        data=c.get(path,headers={'X-Session-Token':token}).json()
        assert data['retrieval']['execution_time_ms']==42
        assert 'content' not in data['articles'][0]
        assert len(data['execution_history'])==1
