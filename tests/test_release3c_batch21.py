import json
import sqlite3
import logging
from datetime import datetime, timezone
from contextlib import closing
import pytest
from app.observability.store import Store, summarize
from app.observability.sink import TelemetryHandler


def event(**changes):
    return dict(dict(event='llm.call.finished', trace_id='a'*32, span_id='b'*16, timestamp=datetime.now(timezone.utc).isoformat(), provider='openai', total_tokens=12), **changes)


def test_migration_and_collision(tmp_path):
    path=tmp_path/'telemetry.db'
    d=event()
    with closing(sqlite3.connect(path)) as c,c:
        c.execute('CREATE TABLE telemetry(trace TEXT,span TEXT,ts TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(trace,span))')
        c.execute('INSERT INTO telemetry VALUES (?,?,?,?)',(d['trace_id'],d['span_id'],d['timestamp'],json.dumps(d)))
    store=Store(path)
    assert store.rows()[0]==[d]
    node=event(event='graph.node.finished',node='supervisor')
    assert store.put(node)
    assert not store.put(node)
    rows,_=Store(path).rows()
    assert len(rows)==2
    assert {r['event'] for r in rows}=={'llm.call.finished','graph.node.finished'}
    assert 'provider' not in next(r for r in rows if r['event']=='graph.node.finished')


def test_migration_rollback(tmp_path):
    path=tmp_path/'telemetry.db'
    with closing(sqlite3.connect(path)) as c,c:
        c.execute('CREATE TABLE telemetry(trace TEXT,span TEXT,ts TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(trace,span))')
        c.execute("INSERT INTO telemetry VALUES ('a','b','c','invalid')")
    with pytest.raises(sqlite3.Error): Store(path)
    with closing(sqlite3.connect(path)) as c:
        assert c.execute('SELECT payload FROM telemetry').fetchone()==('invalid',)
        assert not c.execute("SELECT name FROM sqlite_master WHERE name='telemetry_v2'").fetchone()


def test_unknown_and_partial_cost():
    assert summarize([event()])['providers'][0]['estimated_cost_usd'] is None
    p=summarize([event(),event(estimated_cost_usd=0)])['providers'][0]
    assert p['estimated_cost_usd']==0 and p['cost_known_calls']==1 and p['count']==2


@pytest.mark.parametrize('changes',[{'event':[]},{'timestamp':'invalid'},{'timestamp':None}])
def test_invalid_event(tmp_path,changes):
    assert not Store(tmp_path/'t.db').put(event(**changes))


def test_sink_failure_isolated():
    class Broken:
        def put(self,d): raise sqlite3.OperationalError('locked')
    h=TelemetryHandler(); h.store=Broken()
    h.setFormatter(logging.Formatter('%(message)s'))
    r=logging.LogRecord('test',logging.INFO,'',0,json.dumps(event()),(),None)
    r.itassist_event='llm.call.finished'
    h.emit(r)
    assert h.dropped==1


def test_identity_persistence(tmp_path):
    from app.security.identity import SecureStore
    from app.application.session_service import SessionNotFound
    p=tmp_path/'identity.db'; password='test-only-password-123'
    SecureStore(p).provision('EMP1026','admin',password)
    s=SecureStore(p); sid,token=s.login('EMP1026',password)
    assert s.authenticate(sid,token).role=='admin'
    with pytest.raises(sqlite3.IntegrityError): s.provision('EMP1026','admin',password)
    s.revoke(sid)
    with pytest.raises(SessionNotFound): s.authenticate(sid,token)


def test_api_roles(tmp_path):
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.security.identity import SecureStore
    s=SecureStore(tmp_path/'identity.db'); t=Store(tmp_path/'telemetry.db')
    t.put(event())
    t.put(event(event='conversation.turn.finished',span_id='c'*16))
    with TestClient(create_app(SimpleNamespace(store=s),telemetry_store=t)) as client:
        for i,role in enumerate(('admin','support','employee')):
            eid=f'EMP{i+1}'; password='test-only-password-123'
            s.provision(eid,role,password); sid,token=s.login(eid,password)
            url=f'/api/v1/sessions/{sid}/analytics'; headers={'X-Session-Token':token}
            for suffix in ('','/'+ 'a'*32):
                r=client.get(url+suffix,headers=headers)
                assert r.status_code==(200 if role=='admin' else 403)
            assert client.get(url,headers={'X-Session-Token':'invalid'}).status_code==404
            s.revoke(sid)
            assert client.get(url,headers=headers).status_code==404
