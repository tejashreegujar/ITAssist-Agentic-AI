from app.observability.logging_config import SafeConsole, SafeFile
from app.observability.sink import TelemetryHandler
import json
import logging
from datetime import datetime
import pytest
from app.observability.contracts import Event, Component
from app.observability.json_formatter import JsonFormatter
from app.observability.settings import LoggingSettings
from app.observability.logging_config import configure_logging, SafeFile

@pytest.mark.parametrize('secret', ['sk-proj-example','password123','Bearer token123','EMP1024','raw prompt','raw response','ticket description','secret\nforged log'])
def test_secret_suppression(secret):
    record = logging.LogRecord('app.graph.decision', 40, secret, 1, '%s', (secret,), None)
    record.itassist_event = secret
    record.itassist_component = secret
    record.arbitrary = secret
    assert secret not in JsonFormatter().format(record)
    assert json.loads(JsonFormatter().format(record))['event'] == 'legacy.log'

def test_exception_suppression():
    import sys
    try:
        raise RuntimeError('private exception')
    except RuntimeError:
        record = logging.LogRecord('app.graph', 40, '', 1, 'private message', (), sys.exc_info())
    data = JsonFormatter().format(record)
    assert 'private' not in data
    assert json.loads(data)['exception_present'] is True

def test_contract():
    record = logging.LogRecord('app.api.main', 20, '', 1, 'ignored', (), None)
    record.itassist_event = Event.STARTUP
    record.itassist_component = Component.API
    data = json.loads(JsonFormatter().format(record))
    assert data['event'] == 'application.startup'
    assert data['component'] == 'api'
    assert datetime.fromisoformat(data['timestamp']).utcoffset().total_seconds() == 0

@pytest.mark.parametrize('level',['TRACE','INVALID',''])
def test_invalid_level(level):
    with pytest.raises(ValueError): LoggingSettings(level=level)

@pytest.fixture
def isolated_logging(monkeypatch):
    root = logging.getLogger()
    loggers = [root]+[logging.getLogger(n) for n in ('uvicorn','uvicorn.error','uvicorn.access')]
    saved = [(l,l.handlers[:],l.level,l.propagate) for l in loggers]
    for l,_,_,_ in saved: l.handlers = []
    yield root
    for l,handlers,level,propagate in saved:
        for h in l.handlers: h.close()
        l.handlers = handlers
        l.setLevel(level)
        l.propagate = propagate

def test_rotation_and_reconfiguration(tmp_path, isolated_logging):
    settings = LoggingSettings(tmp_path,'INFO',1024,2)
    assert configure_logging(Component.API,settings)
    assert configure_logging(Component.API,settings)
    handlers = isolated_logging.handlers

    assert len(handlers) == 3

    assert sum(type(h) is SafeConsole for h in handlers) == 1
    assert sum(type(h) is SafeFile for h in handlers) == 1
    assert sum(type(h) is TelemetryHandler for h in handlers) == 1
    logger = logging.getLogger('app.graph.decision')
    logger.debug('not emitted')
    for _ in range(50): logger.info('secret')
    files = list(tmp_path.glob('*.jsonl*'))
    assert len(files) == 3
    for f in files:
        for line in f.read_text().splitlines():
            assert json.loads(line)['level'] == 'INFO'
            assert 'secret' not in line

def test_file_failure(tmp_path, isolated_logging):
    blocked = tmp_path/'blocked'
    blocked.write_text('file')
    assert configure_logging(Component.CLI,LoggingSettings(blocked)) is False
    handlers = isolated_logging.handlers
    assert len(handlers) == 2
    assert sum(type(h) is SafeConsole for h in handlers) == 1
    assert sum(type(h) is TelemetryHandler for h in handlers) == 1
    assert sum(type(h) is SafeFile for h in handlers) == 0
    logging.getLogger('app.graph').error('still running')

def test_emit_failure(tmp_path, isolated_logging, monkeypatch, capsys):
    configure_logging(Component.API,LoggingSettings(tmp_path))
    sink = next(h for h in isolated_logging.handlers if isinstance(h,SafeFile))
    def fail(*args): raise OSError('private disk error')
    monkeypatch.setattr(sink,'shouldRollover',fail)
    logging.getLogger('app.graph').error('private message')
    assert 'private' not in capsys.readouterr().err
