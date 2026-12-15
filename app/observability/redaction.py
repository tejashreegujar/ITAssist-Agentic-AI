"""Fail closed: never serialize arbitrary messages, arguments or extras."""
from .contracts import Event, Component

def safe_fields(record):
    event = getattr(record, 'itassist_event', None)
    component = getattr(record, 'itassist_component', None)
    fields = {'event': event.value if type(event) is Event else Event.LEGACY.value}
    if type(component) is Component:
        fields['component'] = component.value
    # Module names are selected from a closed vocabulary, not copied verbatim.
    name = record.name
    allowed = {'agents', 'api', 'application', 'approvals', 'database', 'graph',
               'knowledge', 'llm', 'observability', 'reliability', 'security', 'tickets', 'tools', 'ui'}
    parts = name.split('.') if type(name) is str else []
    fields['source'] = parts[1] if len(parts) > 1 and parts[0] == 'app' and parts[1] in allowed else 'external'
    fields['exception_present'] = bool(record.exc_info)
    from .context import current, Correlation, request_id
    from .tracing import NODES, STATUSES
    import re, math
    ctx = getattr(record, 'itassist_trace', None) if type(event) is Event and event in (Event.HTTP, Event.TURN, Event.NODE, Event.LLM, Event.AGENT, Event.RAG, Event.SECURITY) else current.get()
    if type(ctx) is Correlation:
        for key, length in (('trace_id',32),('span_id',16),('parent_span_id',16)):
            value = getattr(ctx,key)
            if type(value) is str and re.fullmatch(r'[0-9a-f]{%d}' % length,value):
                fields[key] = value
        rid = request_id(ctx.request_id)
        if rid: fields['request_id'] = rid
    if type(event) is Event and event in (Event.HTTP, Event.TURN, Event.NODE):
        rid = request_id(getattr(record,'itassist_request_id',None))
        if rid: fields['request_id'] = rid
        for key, allowed in (('node',NODES),('status',STATUSES)):
            value = getattr(record,'itassist_'+key,None)
            if type(value) is str and value in allowed: fields[key] = value
        duration = getattr(record,'itassist_duration_ms',None)
        if type(duration) in (int,float) and 0 <= duration <= 1e12 and math.isfinite(duration):
            fields['duration_ms'] = round(duration,3)
        code = getattr(record,'itassist_http_status',None)
        if type(code) is int and 100 <= code <= 599: fields['http_status'] = code
    if type(event) is Event and event in (Event.LLM, Event.AGENT, Event.RAG):
        from .metrics import clean
        values = getattr(record, "itassist_metrics", None)
        if type(values) is dict:
            fields.update(clean(values))
    if event is Event.SECURITY:
        from .security_events import STAGES
        stage = getattr(record, 'itassist_security_stage', None)
        if type(stage) is str and stage in STAGES:
            fields['security_stage'] = stage
    return fields
