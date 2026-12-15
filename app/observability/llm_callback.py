from threading import Lock
from time import perf_counter_ns
from langchain_core.callbacks import BaseCallbackHandler
from .metrics import child_context, emit, usage, cost
from .contracts import Event

class LLMCallback(BaseCallbackHandler):
    """Capture raw message usage before structured output parsing."""
    def __init__(self, provider):
        self.provider = provider
        self._runs = {}
        self._lock = Lock()

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        try:
            with self._lock:
                if len(self._runs) < 4096:
                    self._runs[run_id] = (perf_counter_ns(), child_context())
        except Exception:
            pass

    def _finish(self, run_id, status, response=None):
        try:
            with self._lock:
                run = self._runs.pop(run_id, None)
            if run is None:
                return
            started, ctx = run
            tokens = usage(response) if response is not None else {}
            emit(Event.LLM, ctx, provider=self.provider, status=status,
                 duration_ms=(perf_counter_ns()-started)/1_000_000,
                 estimated_cost_usd=cost(self.provider, tokens), **tokens)
        except Exception:
            pass

    def on_llm_end(self, response, *, run_id, **kwargs):
        self._finish(run_id, 'completed', response)

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._finish(run_id, 'failed')
