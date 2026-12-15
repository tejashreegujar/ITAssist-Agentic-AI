"""Process-owned configuration. Call only at executable startup."""
import logging
from logging.handlers import RotatingFileHandler
from threading import RLock
from .settings import LoggingSettings
from .json_formatter import JsonFormatter
from .contracts import Event, Component

_lock = RLock()

class SafeConsole(logging.StreamHandler):
    def handleError(self, record):
        pass  # Never print raw record or arguments on sink failure.

class SafeFile(RotatingFileHandler):
    def handleError(self, record):
        pass

def configure_logging(component: Component, settings=None):
    settings = settings or LoggingSettings.from_env()
    if type(component) is not Component:
        raise ValueError('Invalid logging component')
    with _lock:
        root = logging.getLogger()
        formatter = JsonFormatter()
        console = SafeConsole()
        from .sink import TelemetryHandler
        handlers = [console, TelemetryHandler()]
        degraded = False
        try:
            settings.directory.mkdir(parents=True, exist_ok=True)
            handlers.append(SafeFile(settings.directory / f'itassist-{component.value}.jsonl',
                maxBytes=settings.max_bytes, backupCount=settings.backups, encoding='utf-8'))
        except OSError:
            degraded = True
        for handler in handlers:
            handler.setFormatter(formatter)
            handler.setLevel(settings.level)
        # Executable owns root handlers; no raw fallback handlers remain.
        for handler in root.handlers[:]:
            root.removeHandler(handler)
            handler.close()
        root.setLevel(settings.level)
        for handler in handlers:
            root.addHandler(handler)
        # Uvicorn normally installs independent plain-text handlers.
        for name in ('uvicorn', 'uvicorn.error', 'uvicorn.access'):
            logger = logging.getLogger(name)
            for handler in logger.handlers[:]:
                logger.removeHandler(handler)
                handler.close()
            logger.propagate = True
            logger.setLevel(logging.NOTSET)
        logger = logging.getLogger('app.observability')
        if degraded:
            logger.warning('logging degraded', extra={'itassist_event':Event.LOGGING_DEGRADED,'itassist_component':component})
        logger.info('startup', extra={'itassist_event':Event.STARTUP,'itassist_component':component})
        return not degraded
