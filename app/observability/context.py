from contextvars import ContextVar
from dataclasses import dataclass
from uuid import uuid4
from contextlib import contextmanager
import re

@dataclass(frozen=True)
class Correlation:
    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    request_id: str | None = None

current = ContextVar('itassist_correlation', default=None)

def request_id(value):
    return value if type(value) is str and re.fullmatch(r'REQ-[0-9a-f]{32}', value) else None

@contextmanager
def scope(*, fresh=False, business_id=None):
    parent = None if fresh else current.get()
    context = Correlation(parent.trace_id if parent else uuid4().hex,
                          uuid4().hex[:16], parent.span_id if parent else None,
                          request_id(business_id) or (parent.request_id if parent else None))
    token = current.set(context)
    try:
        yield context
    finally:
        current.reset(token)
