from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from app.api.main import create_app
from app.application.session_service import SessionStore, ConversationService

class Graph:
    def __init__(self): self.states={}
    def get_state(self,config): return SimpleNamespace(values=self.states.get(config['configurable']['thread_id'],{}))

def execute(graph,thread,query):
    state={'final_response':query,'request_status':'completed'}
    graph.states[thread]=state
    return state

@pytest.fixture
def client(tmp_path):
    s=ConversationService(Graph(),SessionStore(tmp_path/'sessions.db'),execute)
    with TestClient(create_app(s)) as c: yield c

def session(c):
    r=c.post('/api/v1/sessions'); assert r.status_code==201
    d=r.json(); return '/api/v1/sessions/'+d['session_id'],{'X-Session-Token':d['session_token']}

def test_health(client):
    assert client.get('/health/live').status_code==200
    assert client.get('/health/ready').status_code==200

def test_message(client):
    url,h=session(client)
    assert client.post(url+'/messages',headers=h,json={'message':'VPN'}).json()['response']=='VPN'
    assert client.get(url,headers=h).json()['response']=='VPN'

def test_isolation(client):
    url,h=session(client); other,oh=session(client)
    assert client.get(url,headers=oh).status_code==404
    assert client.post(url+'/messages',headers=oh,json={'message':'VPN'}).status_code==404
    assert client.get(other,headers=oh).json()['response'] is None

def test_validation(client):
    url,h=session(client)
    assert client.post(url+'/messages',headers=h,json={'message':' '}).status_code==422
    assert client.post(url+'/messages',headers=h,json={'message':'/approve APR-X'}).status_code==400

def test_approval_missing(client):
    url,h=session(client)
    assert client.post(url+'/approvals/APR-X/approve',headers=h).status_code==404
    assert client.get(url+'/approvals',headers=h).json()==[]

def test_persistence(tmp_path):
    path=tmp_path/'sessions.db'; sid,token=SessionStore(path).create()
    assert SessionStore(path).verify(sid,token)==sid
