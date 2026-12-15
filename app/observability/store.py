"""Bounded local telemetry storage; only sanitized typed spans are accepted."""
import sqlite3, json, os, re, math
from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone, timedelta
from .contracts import Event
from .metrics import clean
from .tracing import NODES, STATUSES

DEFAULT = Path(__file__).resolve().parents[2]/'data'/'observability.db'
EVENTS = {e.value for e in (Event.HTTP,Event.TURN,Event.NODE,Event.LLM,Event.AGENT,Event.RAG,Event.SECURITY)}

def sanitize(d):
    if not isinstance(d, dict) or not isinstance(d.get('event'), str) or d['event'] not in EVENTS: return None
    out={'event':d['event']}
    for k,n in [('trace_id',32),('span_id',16),('parent_span_id',16)]:
        v=d.get(k)
        if isinstance(v,str) and re.fullmatch('[0-9a-f]{%d}'%n,v): out[k]=v
    if not all(k in out for k in ('trace_id','span_id')): return None
    try: t=datetime.fromisoformat(d['timestamp'])
    except (KeyError, TypeError, ValueError): return None
    if t.tzinfo is None: return None
    out['timestamp']=t.astimezone(timezone.utc).isoformat()
    if d['event'] == Event.SECURITY:
        from .security_events import STAGES
        stage = d.get('security_stage')
        if type(stage) is not str or stage not in STAGES: return None
        out['security_stage'] = stage
        if isinstance(d.get('request_id'),str) and re.fullmatch('REQ-[0-9a-f]{32}',d['request_id']): out['request_id']=d['request_id']
        return out
    fields = {Event.LLM: {'provider','status','duration_ms','input_tokens','output_tokens','total_tokens','estimated_cost_usd'}, Event.AGENT: {'status','agent','action','route','duration_ms'}, Event.RAG: {'status','retrieval_method','retrieval_outcome','result_count','duration_ms','top_relevance','top_coverage'}}
    out.update({k:v for k,v in clean(d).items() if k in fields.get(d['event'], {'status','duration_ms'})})
    if isinstance(d.get('status'), str) and d['status'] in STATUSES: out['status']=d['status']
    if isinstance(d.get('node'), str) and d['node'] in NODES: out['node']=d['node']
    if type(d.get('http_status')) is int and 100<=d['http_status']<=599: out['http_status']=d['http_status']
    if isinstance(d.get('request_id'),str) and re.fullmatch('REQ-[0-9a-f]{32}',d['request_id']): out['request_id']=d['request_id']
    return out

class Store:
    def __init__(self,path=DEFAULT):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.connect()) as c,c:
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('BEGIN IMMEDIATE')
            schema = c.execute('PRAGMA table_info(telemetry)').fetchall()
            ddl = '(trace TEXT NOT NULL, span TEXT NOT NULL, event TEXT NOT NULL, ts TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(trace,span,event))'
            if not schema:
                c.execute('CREATE TABLE telemetry '+ddl)
            elif [r[1] for r in schema if r[5]] == ['trace','span']:
                c.execute('CREATE TABLE telemetry_v2 '+ddl)
                c.execute("INSERT INTO telemetry_v2 SELECT trace,span,json_extract(payload,'$.event'),ts,payload FROM telemetry")
                c.execute('DROP TABLE telemetry')
                c.execute('ALTER TABLE telemetry_v2 RENAME TO telemetry')
            elif [r[1] for r in schema if r[5]] != ['trace','span','event']:
                raise RuntimeError('Unsupported telemetry schema')
            c.execute('CREATE INDEX IF NOT EXISTS telemetry_ts ON telemetry(ts)')
    def connect(self): return sqlite3.connect(self.path,timeout=.25)
    def put(self,d):
        d=sanitize(d)
        if d is None: return False
        try: days=int(os.getenv('ITASSIST_TELEMETRY_RETENTION_DAYS','30'))
        except ValueError: days=30
        if not 1<=days<=365: days=30
        cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
        with closing(self.connect()) as c,c:
            c.execute('DELETE FROM telemetry WHERE ts<?',(cutoff,))
            if d['timestamp']<cutoff: return False
            return c.execute('INSERT OR IGNORE INTO telemetry VALUES (?,?,?,?,?)',(d['trace_id'],d['span_id'],d['event'],d['timestamp'],json.dumps(d,allow_nan=False))).rowcount==1
    def rows(self,hours=24,trace=None):
        cutoff=(datetime.now(timezone.utc)-timedelta(hours=hours)).isoformat()
        with closing(self.connect()) as c:
            if trace: rows=c.execute('SELECT payload FROM telemetry WHERE trace=? AND ts>=? ORDER BY ts LIMIT 10001',(trace,cutoff)).fetchall()
            else: rows=c.execute('SELECT payload FROM telemetry WHERE ts>=? ORDER BY ts DESC LIMIT 10001',(cutoff,)).fetchall()
        return [json.loads(r[0]) for r in rows[:10000]],len(rows)>10000

def summarize(rows):
    def stats(rs):
        times=sorted(r['duration_ms'] for r in rs if 'duration_ms' in r)
        return {'count':len(rs),'failed':sum(r.get('status')=='failed' for r in rs),'avg_ms':sum(times)/len(times) if times else None,**{f'p{p}_ms':times[math.ceil(len(times)*p/100)-1] if times else None for p in (95,99)}}
    llm=[r for r in rows if r['event']==Event.LLM]
    providers=[]
    for p in ('openai','google'):
        rs=[r for r in llm if r.get('provider')==p]
        providers.append({'provider':p,**stats(rs),**{k:(sum(r[k] for r in rs if k in r) if any(k in r for r in rs) else None) for k in ('input_tokens','output_tokens','total_tokens','estimated_cost_usd')},'cost_known_calls':sum('estimated_cost_usd' in r for r in rs),'usage_known_calls':sum('total_tokens' in r for r in rs)})
    from .security_events import summarize_security
    return {'security':summarize_security(rows),'turns':stats([r for r in rows if r['event']==Event.TURN]),'providers':providers,'agents':[{'agent':a,'count':sum(r.get('agent')==a for r in rows if r['event']==Event.AGENT)} for a in sorted({r['agent'] for r in rows if r['event']==Event.AGENT and 'agent' in r})],'nodes':[{'node':n,**stats([r for r in rows if r['event']==Event.NODE and r.get('node')==n])} for n in sorted(NODES)],'rag':[{'method':m,**stats(rs),'fallbacks':sum(r.get('retrieval_outcome')=='keyword_fallback' for r in rs),'no_match':sum(r.get('status')=='no_match' for r in rs),'mean_relevance':sum(scores)/len(scores) if scores else None} for m in ('keyword','hybrid','semantic') for rs in [[r for r in rows if r['event']==Event.RAG and r.get('retrieval_method')==m]] for scores in [[r['top_relevance'] for r in rs if 'top_relevance' in r]]]}
