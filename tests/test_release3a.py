import pytest
from app.security.identity import SecureStore,principal,Principal,allowed,actor
from app.application.session_service import SessionNotFound

def test_identity(tmp_path):
    s=SecureStore(tmp_path/'s.db'); s.provision('EMP1024','employee','long-password-123')
    with pytest.raises(SessionNotFound): s.login('EMP1024','wrong')
    sid,t=s.login('EMP1024','long-password-123')
    assert s.authenticate(sid,t)==Principal('EMP1024','employee')
    with pytest.raises(SessionNotFound): s.verify(sid,'wrong')
    s.revoke(sid)
    with pytest.raises(SessionNotFound): s.verify(sid,t)

def test_scope():
    t=principal.set(Principal('EMP1024','employee'))
    try:
        assert allowed('EMP1024') and not allowed('EMP9999')
        assert actor()=='EMP1024'
    finally: principal.reset(t)
    assert actor()=='LOCAL_CLI'

def test_legacy_denied(tmp_path):
    from app.application.session_service import SessionStore
    path=tmp_path/'s.db'; sid,t=SessionStore(path).create()
    with pytest.raises(SessionNotFound): SecureStore(path).verify(sid,t)

def test_secure_api(tmp_path):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.application.session_service import ConversationService
    from types import SimpleNamespace
    class Graph:
        def get_state(self,config): return SimpleNamespace(values={})
    def execute(graph,thread,query):
        return {'final_response':actor(),'request_status':'completed'}
    store=SecureStore(tmp_path/'s.db'); store.provision('EMP1024','employee','long-password-123')
    with TestClient(create_app(ConversationService(Graph(),store,execute))) as c:
        assert c.post('/api/v1/sessions').status_code==401
        assert c.post('/api/v1/sessions',json={'employee_id':'EMP1024','password':'wrong'}).status_code==404
        d=c.post('/api/v1/sessions',json={'employee_id':'EMP1024','password':'long-password-123'}).json()
        url='/api/v1/sessions/'+d['session_id']; h={'X-Session-Token':d['session_token']}
        assert c.post(url+'/messages',headers=h,json={'message':'hello'}).json()['response']=='EMP1024'
        assert c.post(url+'/approvals/APR-X/approve',headers=h).status_code==403
        assert c.post(url+'/logout',headers=h).status_code==200
        assert c.get(url,headers=h).status_code==404

def test_expiry(tmp_path):
    import sqlite3
    s=SecureStore(tmp_path/'s.db'); s.provision('EMP1024','support','long-password-123'); sid,t=s.login('EMP1024','long-password-123')
    with sqlite3.connect(s.path) as c: c.execute('UPDATE secure_sessions SET expires_at=? WHERE id=?',('2000-01-01T00:00:00+00:00',sid))
    with pytest.raises(SessionNotFound): s.verify(sid,t)

def test_tool_scope(monkeypatch):
    from app.tools import ticket_lookup, ticket_creation
    monkeypatch.setattr(ticket_lookup,'get_ticket',lambda _: {'employee_id':'EMP9999','ticket_id':'TKT1'})
    def forbidden(*a,**k): raise AssertionError('unauthorized access')
    monkeypatch.setattr(ticket_lookup,'get_employee',forbidden)
    monkeypatch.setattr(ticket_creation,'get_employee',forbidden)
    t=principal.set(Principal('EMP1024','employee'))
    try:
        assert not ticket_lookup.lookup_ticket('TKT1')['success']
        assert not ticket_lookup.lookup_employee_tickets('EMP9999')['success']
        assert not ticket_creation.create_support_ticket('EMP9999','VPN failure')['success']
    finally: principal.reset(t)
