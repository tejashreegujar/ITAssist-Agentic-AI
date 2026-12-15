"""Real graph and SQLite persistence; only the LLM boundary is simulated."""
import json
import sqlite3
from contextlib import closing
from unittest.mock import Mock
from datetime import datetime, timedelta, timezone

import httpx
import openai
import pytest
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from app.database import db, employee_repository
from app.database.ticket_repository import create_ticket, get_ticket
from app.graph import decision, workflow, nodes

TABLES = {'tickets': 'id', 'approval_requests': 'approval_id',
          'approval_executions': 'approval_id', 'approval_audit_log': 'event_id',
          'idempotency_requests': 'request_id'}
SECRET = 'SYNTHETIC_DATABASE_FAULT'


def snapshot(path):
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as c:
        c.execute('BEGIN')
        assert c.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
        assert c.execute('PRAGMA foreign_key_check').fetchall() == []
        return {table: c.execute(f'SELECT * FROM {table} ORDER BY {key}').fetchall()
                for table, key in TABLES.items()}


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    path = tmp_path / 'tickets.db'
    employees = tmp_path / 'employees.json'
    employees.write_text(json.dumps([{'employee_id': 'EMP1024', 'name': 'Test Employee',
                                      'department': 'IT', 'email': 'test@example.invalid'}]), encoding='utf-8')
    monkeypatch.setattr(db, 'DATABASE_PATH', path)
    monkeypatch.setattr(employee_repository, 'EMPLOYEE_FILE', employees)
    db.initialize_database()
    seed = create_ticket('EMP1024', 'VPN connection failure', 'VPN', 'High', request_id='REQ-SEED-001')
    assert seed['created']
    ticket_id = seed['ticket']['ticket_id']
    assert get_ticket(ticket_id)['employee_id'] == 'EMP1024'
    now = datetime.now(timezone.utc)
    with db.get_connection(immediate=True) as c:
        c.execute('''INSERT INTO approval_requests
          (approval_id,request_id,session_id,employee_id,issue,category,priority,approval_type,status,
           existing_ticket_id,similarity_score,created_at,expires_at,decided_at,decided_by,policy_version)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
          ('APR-SEED','REQ-SEED-APPROVAL','SESSION-SEED','EMP1024','VPN issue','VPN','High',
           'similarity_duplicate','approved',ticket_id,.95,now.isoformat(),
           (now+timedelta(minutes=30)).isoformat(),now.isoformat(),'EMP1024','test'))
        c.execute('''INSERT INTO approval_audit_log
          (approval_id,event_type,previous_status,new_status,actor_id,event_at) VALUES (?,?,?,?,?,?)''',
          ('APR-SEED','approved','pending','approved','EMP1024',now.isoformat()))
        c.execute('INSERT INTO approval_executions VALUES (?,?)', ('APR-SEED','{}'))
    before = snapshot(path)
    assert all(before.values()), 'Every monitored table must have a seed record'
    employee_before = employees.read_bytes()
    model = Mock()
    monkeypatch.setattr(decision, 'get_active_provider', lambda: 'openai')
    monkeypatch.setattr(decision, 'get_decision_model', lambda: model)
    response_model = Mock(side_effect=AssertionError('Unexpected response LLM'))
    monkeypatch.setattr(nodes, 'get_chat_model', response_model)
    graph = workflow.build_graph(checkpointer=InMemorySaver())
    def send(message):
        return graph.invoke({'messages':[HumanMessage(content=message)]},
                            config={'configurable':{'thread_id':'database-isolation'}})
    def unchanged():
        assert snapshot(path) == before
        assert employees.read_bytes() == employee_before
        response_model.assert_not_called()
    yield model, send, unchanged, ticket_id
    unchanged()


def assert_failed(result):
    assert result['request_status'] == 'failed'
    assert result['error_code'] == 'DECISION_FAILED'
    assert result['supervisor_action'] == 'reject'
    assert result['pending_intent'] is None
    assert result['tool_result'] is None
    assert not result.get('approval_id')
    assert not {'ticket_creation','ticket_lookup','knowledge_search'}.intersection(
        e['node'] for e in result['execution_history'])


@pytest.mark.parametrize('kind', ['timeout','authentication','invalid-output'])
def test_failure_isolation(isolated, kind):
    model, send, unchanged, _ = isolated
    if kind == 'timeout':
        model.invoke.side_effect = TimeoutError(SECRET)
    elif kind == 'authentication':
        response = httpx.Response(401, request=httpx.Request('POST','https://example.invalid'))
        model.invoke.side_effect = openai.AuthenticationError(SECRET,response=response,body=None)
    else:
        model.invoke.return_value = {'invalid': SECRET}
    assert_failed(send('Create a support ticket for EMP1024. Printer failure.'))
    unchanged()


def test_pending_failure(isolated):
    model, send, unchanged, _ = isolated
    model.invoke.side_effect = [decision.IntentDecision(intent='ticket_creation',employee_id='EMP1024'), TimeoutError(SECRET)]
    pending = send('Create a support ticket for EMP1024')
    assert pending['request_status'] == 'awaiting_input'
    unchanged()
    failed = send('Printer failure')
    assert_failed(failed)
    assert failed['request_id'] == pending['request_id']
    unchanged()


def test_stale_context(isolated):
    model, send, unchanged, _ = isolated
    model.invoke.side_effect = [decision.IntentDecision(intent='ticket_creation',employee_id='EMP1024'), TimeoutError(SECRET), decision.IntentDecision(intent='clarification')]
    assert send('Create a support ticket for EMP1024')['request_status'] == 'awaiting_input'
    failed = send('Printer failure')
    assert_failed(failed)
    recovered = send('Hello')
    assert recovered['request_status'] == 'completed'
    assert recovered['request_id'] != failed['request_id']
    assert recovered['employee_id'] is None and recovered['issue'] is None
    assert recovered['tool_result'] is None
    unchanged()


def test_repeated_failures(isolated):
    model, send, unchanged, _ = isolated
    model.invoke.side_effect = TimeoutError(SECRET)
    ids = set()
    for _ in range(3):
        result = send('Create a support ticket for EMP1024. Printer failure.')
        assert_failed(result)
        ids.add(result['request_id'])
        unchanged()
    assert len(ids) == 3
    assert model.invoke.call_count == 3


def test_read_only_recovery(isolated):
    model, send, unchanged, ticket_id = isolated
    model.invoke.side_effect = [TimeoutError(SECRET), decision.IntentDecision(intent='ticket_lookup',ticket_id=ticket_id)]
    failed = send('Create a support ticket for EMP1024. Printer failure.')
    assert_failed(failed)
    unchanged()
    recovered = send(f'Check ticket {ticket_id}')
    assert recovered['request_status'] == 'completed'
    assert recovered['error_code'] is None
    assert recovered['request_id'] != failed['request_id']
    assert ticket_id in recovered['final_response']
    assert recovered['supervisor_route'] == 'ticket_lookup'
    assert 'ticket_lookup' in [e['node'] for e in recovered['execution_history']]
    unchanged()
