import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
import pytest
from app.observability.context import current, scope
from app.observability.contracts import Event
from app.observability.tracing import span, observe_node
from app.observability.json_formatter import JsonFormatter
from app.observability.middleware import TraceMiddleware

RID = 'REQ-' + 'a'*32

def test_nested():
    with scope() as root:
        with scope(business_id=RID) as child:
            assert child.trace_id == root.trace_id
            assert child.parent_span_id == root.span_id
            assert child.span_id != root.span_id
            assert child.request_id == RID
        assert current.get() == root
    assert current.get() is None

def test_exception_cleanup():
    with pytest.raises(RuntimeError):
        with span(Event.TURN): raise RuntimeError('secret')
    assert current.get() is None

def test_thread_isolation():
    def run(_):
        with scope() as ctx: return ctx.trace_id
    with ThreadPoolExecutor(4) as pool:
        assert len(set(pool.map(run,range(20)))) == 20
    assert current.get() is None

def test_async_isolation():
    async def run():
        async def worker():
            with scope() as ctx:
                await asyncio.sleep(0)
                assert current.get() == ctx
                return ctx.trace_id
        assert len(set(await asyncio.gather(*(worker() for _ in range(10))))) == 10
    asyncio.run(run())

def test_node_correlation(caplog):
    caplog.set_level(logging.INFO)
    with span(Event.TURN):
        result = observe_node('initialize_request',lambda s: {'request_id':RID})({'request_id':'REQ-'+'b'*32})
        observe_node('decision',lambda s: {})(result)
    records = [json.loads(JsonFormatter().format(r)) for r in caplog.records]
    nodes = [r for r in records if r['event']=='graph.node.finished']
    assert len(nodes)==2
    assert all(r['request_id']==RID and r['duration_ms']>=0 for r in nodes)
    assert nodes[0]['trace_id']==nodes[1]['trace_id']
    assert nodes[0]['span_id']!=nodes[1]['span_id']

def test_finalize_preserved():
    updates={'execution_history':[{'node':'finalize_request'}],'request_status':'awaiting_input'}
    assert observe_node('finalize_request',lambda s: updates)({}) is updates

def test_metadata_rejection():
    r=logging.LogRecord('app.graph',20,'',1,'secret',(),None)
    r.itassist_event=Event.NODE
    r.itassist_request_id='secret'
    r.itassist_node='secret'
    r.itassist_status='secret'
    r.itassist_duration_ms=float('nan')
    assert 'secret' not in JsonFormatter().format(r)
    assert 'duration_ms' not in json.loads(JsonFormatter().format(r))

def test_sink_failure(monkeypatch):
    def fail(*a,**kw): raise OSError('secret')
    monkeypatch.setattr(logging.Logger,'log',fail)
    assert observe_node('decision',lambda s: {'ok':True})({}) == {'ok':True}
    assert current.get() is None

@pytest.mark.parametrize('code',[200,403,422,500])
def test_http(code,caplog):
    caplog.set_level(logging.INFO)
    async def app(scope,receive,send):
        assert current.get() is not None
        await send({'type':'http.response.start','status':code})
    async def send(message): pass
    asyncio.run(TraceMiddleware(app)({'type':'http'},None,send))
    data=json.loads(JsonFormatter().format(caplog.records[-1]))
    assert data['http_status']==code
    assert data['status']==('failed' if code>=400 else 'completed')
    assert current.get() is None
