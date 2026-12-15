from datetime import datetime,timezone
from app.observability.store import Store,summarize

def event():
    return dict(event='llm.call.finished',trace_id='a'*32,span_id='b'*16,timestamp=datetime.now(timezone.utc).isoformat(),provider='openai',total_tokens=12,duration_ms=10,raw_prompt='secret')

def test_persistence(tmp_path):
    p=tmp_path/'telemetry.db'; s=Store(p)
    assert s.put(event())
    assert not s.put(event())
    rows,_=Store(p).rows()
    assert len(rows)==1 and 'raw_prompt' not in rows[0]
    assert summarize(rows)['providers'][0]['total_tokens']==12

def test_invalid(tmp_path):
    s=Store(tmp_path/'t.db'); d=event(); d['trace_id']='secret'
    assert not s.put(d)

def test_empty():
    assert summarize([])['turns']['p95_ms'] is None
