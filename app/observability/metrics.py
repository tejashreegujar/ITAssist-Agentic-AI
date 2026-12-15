"""Allowlisted, best-effort metrics; no business content or credentials."""
import logging
import math
import os
from uuid import uuid4
from .context import current, Correlation
from .contracts import Event

ENUMS = {
    'provider': {'openai', 'google'},
    'status': {'completed', 'failed', 'success', 'no_match'},
    'retrieval_method': {'keyword', 'hybrid', 'semantic'},
    'retrieval_outcome': {'ok', 'keyword_fallback', 'started'},
    'agent': {'knowledge_agent', 'ticket_agent', 'clarification_handler', 'response_agent', 'decision_agent', 'supervisor', 'error_handler'},
    'action': {'delegate', 'clarify', 'reject', 'respond', 'complete'},
    'route': {'knowledge_search', 'ticket_lookup', 'ticket_creation', 'response'},
}
COUNTS = {'input_tokens', 'output_tokens', 'total_tokens', 'result_count'}
NUMBERS = {'duration_ms', 'estimated_cost_usd', 'top_relevance', 'top_coverage'}

def clean(values):
    out = {}
    for key, value in values.items():
        if key in ENUMS and type(value) is str and value in ENUMS[key]:
            out[key] = value
        elif key in COUNTS and type(value) is int and 0 <= value <= 10**12:
            out[key] = value
        elif key in NUMBERS and type(value) in (int, float) and 0 <= value <= (1 if key.startswith('top_') else 10**12) and math.isfinite(value):
            out[key] = round(value, 9)
    return out

def child_context():
    parent = current.get()
    return Correlation(parent.trace_id if parent else uuid4().hex, uuid4().hex[:16], parent.span_id if parent else None, parent.request_id if parent else None)

def emit(event, ctx=None, **values):
    try:
        logging.getLogger('app.observability.metrics').info('metric', extra={'itassist_event': event, 'itassist_trace': ctx or child_context(), 'itassist_metrics': clean(values)})
    except Exception:
        pass

def usage(result):
    # One logical chat invocation; do not sum alternative generations.
    try:
        message = result.generations[0][0].message
        data = getattr(message, 'usage_metadata', None)
        if not isinstance(data, dict) or not data:
            output = getattr(result, 'llm_output', None) or {}
            data = output.get('token_usage') or output.get('usage_metadata') or {}
        return clean({k: data.get(k, data.get(alias)) for k, alias in [('input_tokens','prompt_tokens'), ('output_tokens','completion_tokens'), ('total_tokens','total_tokens')]})
    except Exception:
        return {}

def cost(provider, tokens):
    # Explicit operator-supplied blended USD per million tokens, not billing.
    try:
        if provider not in ENUMS['provider']:
            return None
        prefix = 'ITASSIST_' + provider.upper()
        a = float(os.environ[prefix+'_INPUT_USD_PER_MILLION'])
        b = float(os.environ[prefix+'_OUTPUT_USD_PER_MILLION'])
        if not all(math.isfinite(v) and 0 <= v <= 10**6 for v in (a,b)):
            return None
        return (tokens['input_tokens']*a + tokens['output_tokens']*b)/1_000_000
    except (KeyError, ValueError, TypeError, OverflowError):
        return None

def retrieval(result, retriever):
    try:
        articles = result.articles
        first = articles[0] if articles else {}
        diagnostics = getattr(retriever, 'last_diagnostics', {}) or {}
        emit(Event.RAG, status=result.status, retrieval_method=result.retrieval_method,
             retrieval_outcome=diagnostics.get('status'), result_count=result.result_count,
             duration_ms=result.execution_time_ms, top_relevance=first.get('relevance_score'), top_coverage=first.get('query_coverage'))
    except Exception:
        pass

