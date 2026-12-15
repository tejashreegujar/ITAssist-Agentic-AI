from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
import pytest
from contextvars import copy_context
from app.database import db
from app.database.approval_repository import ApprovalRepository
from app.approvals.contracts import ApprovalRequest, ApprovalType, ApprovalCommand, ApprovalAction
from app.approvals.execution import execute_approved
from app.knowledge.hybrid import HybridKnowledgeRetriever

@pytest.fixture
def approved(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DATABASE_PATH', tmp_path/'test.db')
    monkeypatch.setattr('app.approvals.execution.get_employee', lambda _: {'employee_id':'EMP1024'})
    db.initialize_database()
    now = datetime.now(timezone.utc)
    repo = ApprovalRepository()
    a = ApprovalRequest(approval_id='APR-1',request_id='REQ-1',session_id='SES-1',employee_id='EMP1024',issue='VPN connection failure',category='VPN',priority='High',approval_type=ApprovalType.SIMILARITY_DUPLICATE,existing_ticket_id='TKT-OLD',similarity_score=.95,created_at=now,expires_at=now+timedelta(minutes=30))
    repo.create(a)
    repo.apply_decision(ApprovalCommand(approval_id='APR-1',action=ApprovalAction.APPROVE,actor_id='TEST'),session_id='SES-1')
    return dict(approval_id='APR-1',session_id='SES-1',request_id='REQ-1')

def test_atomic_replay(approved):
    with ThreadPoolExecutor(max_workers=4) as pool:
        contexts = [copy_context() for _ in range(4)]
        results = list(
            pool.map(
                lambda ctx: ctx.run(
                    execute_approved,
                    **approved
                ),
                contexts
            )
        )
    assert all(r==results[0] for r in results)
    assert results[0]['created']
    with db.get_connection() as conn:
        assert conn.execute('select count(*) from tickets').fetchone()[0]==1

def test_wrong_session(approved):
    with pytest.raises(ValueError):
        execute_approved(**{**approved,'session_id':'OTHER'})

def test_exact_block(approved):
    from app.database.ticket_repository import create_ticket
    create_ticket('EMP1024','VPN connection failure','VPN','High')
    assert not execute_approved(**approved)['created']

def test_hybrid_ranking():
    class Encoder:
        def encode(self, texts, **kwargs):
            return [[1,0],[0,1],[1,0]]
    articles=[dict(article_id='A',title='A',content='A',relevance_score=.8),dict(article_id='B',title='B',content='B',relevance_score=.7)]
    r=HybridKnowledgeRetriever(lambda _:articles,Encoder())
    assert r.retrieve('vpn')[0]['article_id']=='B'

def test_empty_hybrid():
    assert HybridKnowledgeRetriever(lambda _:[]).retrieve('vpn')==[]
