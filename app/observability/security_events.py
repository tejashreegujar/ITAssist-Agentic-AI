"""Closed security event schema; no content, identity or credentials."""
import logging
from .contracts import Event
from .metrics import child_context

STAGES = frozenset(('input','context','decision_output','rag_source','grounded_output','rendered_output'))
ERROR_CODES = frozenset(('AI_SECURITY_REJECTED','AI_SECURITY_UNTRUSTED_SOURCE','AI_SECURITY_UNSAFE_OUTPUT'))

def record_block(stage):
    if type(stage) is not str or stage not in STAGES:
        return
    try:
        logging.getLogger('app.observability.security').warning('security block', extra={
            'itassist_event': Event.SECURITY, 'itassist_trace': child_context(),
            'itassist_security_stage': stage})
    except Exception:
        pass

def summarize_security(rows):
    blocks = [r for r in rows if r['event'] == Event.SECURITY and r.get('security_stage') in STAGES]
    traces = {r['trace_id'] for r in blocks}
    turns = [r for r in rows if r['event'] == Event.TURN]
    return {'blocks':len(blocks), 'blocked_turns':sum(r.get('trace_id') in traces for r in turns),
            'other_failed_turns':sum(r.get('status')=='failed' and r.get('trace_id') not in traces for r in turns),
            'pre_llm_blocks':sum(r['security_stage'] in ('input','context') for r in blocks),
            'by_stage':[{'stage':s,'count':sum(r['security_stage']==s for r in blocks)} for s in sorted(STAGES)],
            'traces':list(dict.fromkeys(r['trace_id'] for r in blocks))[:100]}
