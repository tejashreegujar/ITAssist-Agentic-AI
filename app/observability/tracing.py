import logging
from contextlib import contextmanager
from time import perf_counter_ns
from dataclasses import dataclass
from .context import scope, current, request_id
from .contracts import Event

NODES = frozenset(('initialize_request','cancel_request','decision','supervisor',
                   'knowledge_search','ticket_lookup','ticket_creation','response','finalize_request'))
STATUSES = frozenset(('completed','failed','cancelled','awaiting_input','awaiting_approval','processing','new'))

@dataclass
class Outcome:
    request_id: str | None = None
    status: str = 'completed'
    http_status: int | None = None

@contextmanager
def span(event, *, node=None, fresh=False, business_id=None):
    with scope(fresh=fresh, business_id=business_id) as ctx:
        outcome = Outcome(request_id=ctx.request_id)
        start = perf_counter_ns()
        try:
            yield outcome
        except BaseException:
            outcome.status = 'failed'
            raise
        finally:
            try:
                logging.getLogger('app.observability.tracing').log(
                    logging.ERROR if outcome.status == 'failed' else logging.INFO,
                    'span finished', extra={'itassist_event':event,
                    'itassist_trace':ctx, 'itassist_request_id':request_id(outcome.request_id),
                    'itassist_node':node, 'itassist_status':outcome.status,
                    'itassist_duration_ms':(perf_counter_ns()-start)/1_000_000,
                    'itassist_http_status':outcome.http_status})
            except Exception:
                pass

def observe_node(name, handler):
    def execute(state):
        # Initialization can replace a previous request ID: never attach that old ID.
        rid = None if name == 'initialize_request' else state.get('request_id')
        with span(Event.NODE, node=name, business_id=rid) as outcome:
            updates = handler(state)
            merged = {**state, **updates}
            outcome.request_id = merged.get('request_id')
            outcome.status = ('failed' if merged.get('error') else 'completed')
            if name in ('finalize_request','cancel_request'):
                outcome.status = merged.get('request_status', outcome.status)
            if name == "supervisor":
                from .metrics import emit
                emit(Event.AGENT, status=outcome.status, agent=merged.get("assigned_agent"),
                     action=merged.get("supervisor_action"), route=merged.get("supervisor_route"))
            return updates
    return execute
