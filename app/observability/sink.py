import logging, json
from .store import Store
class TelemetryHandler(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.store=None
        self.dropped=0
    def emit(self,record):
        from .contracts import Event
        if getattr(record,'itassist_event',None) not in (Event.HTTP,Event.TURN,Event.NODE,Event.LLM,Event.AGENT,Event.RAG,Event.SECURITY): return
        try:
            if self.store is None: self.store=Store()
            self.store.put(json.loads(self.format(record)))
        except Exception:
            self.dropped+=1
