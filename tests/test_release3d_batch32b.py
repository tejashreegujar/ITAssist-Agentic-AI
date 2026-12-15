import json
import logging
import pytest
from app.observability.security_events import record_block, STAGES, summarize_security
from app.observability.context import scope
from app.observability.json_formatter import JsonFormatter
from app.observability.store import Store, sanitize

@pytest.mark.parametrize('stage', sorted(STAGES))
def test_security_event(stage, caplog, tmp_path):
    with scope(fresh=True, business_id='REQ-'+'a'*32) as ctx:
        with caplog.at_level(logging.WARNING):
            record_block(stage)
    payload=json.loads(JsonFormatter().format(caplog.records[-1]))
    assert payload['parent_span_id']==ctx.span_id
    assert payload['trace_id']==ctx.trace_id
    assert payload['request_id']=='REQ-'+'a'*32
    payload.update(prompt='private test content', input_tokens=123)
    store=Store(tmp_path/'telemetry.db')
    assert store.put(payload)
    rows,_=store.rows()
    assert rows[0]['security_stage']==stage
    assert 'prompt' not in rows[0] and 'input_tokens' not in rows[0]
    assert summarize_security(rows)['blocks']==1
    assert sanitize({**payload,'security_stage':'private test content'}) is None

def test_unknown_stage(caplog):
    record_block('private test content')
    assert not caplog.records

def test_failure_separation():
    rows=[{'event':'security.policy.blocked','trace_id':'a','security_stage':'input'},
          {'event':'conversation.turn.finished','trace_id':'a','status':'failed'},
          {'event':'conversation.turn.finished','trace_id':'b','status':'failed'}]
    result=summarize_security(rows)
    assert result['blocked_turns']==1 and result['other_failed_turns']==1
