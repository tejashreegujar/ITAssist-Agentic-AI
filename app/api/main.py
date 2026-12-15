"""Local authenticated API composition root."""
import logging
import sqlite3
import asyncio
from contextlib import suppress, nullcontext
from app.reliability.receipts import Receipts
from app.reliability.rate_limit import LoginLimit
from fastapi.exceptions import RequestValidationError
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Request, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from app.application.session_service import SessionStore, ConversationService, SessionNotFound

from app.security.identity import SecureStore, principal, local_execution

ROOT = Path(__file__).resolve().parents[2]
class Message(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    message: str = Field(min_length=1,max_length=4000)
class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_id: str = Field(min_length=1,max_length=32)
    password: str = Field(min_length=1,max_length=128)
class SessionCreated(BaseModel):
    session_id: str
    session_token: str
class Turn(BaseModel):
    response: str | None = None
    request_id: str | None = None
    request_status: str | None = None
    intent: str | None = None
    approval_id: str | None = None
    approval_status: str | None = None
    error_code: str | None = None

def public(state):
    return Turn(response=state.get('final_response'), **{k:state.get(k) for k in Turn.model_fields if k!='response'})

def reconcile_expired():
    from app.database.approval_repository import ApprovalRepository
    return ApprovalRepository().expire_pending()

async def expiry_loop():
    while True:
        await asyncio.sleep(30)
        try: await asyncio.to_thread(reconcile_expired)
        except Exception as exc:
            logging.getLogger(__name__).error('Approval reconciliation failed: %s',type(exc).__name__)

def create_app(service=None, telemetry_store=None):
    limiter=LoginLimit()
    @asynccontextmanager
    async def lifespan(app):
        if service is not None:
            app.state.service = service
            app.state.receipts = Receipts(service.store.path)
            yield
            return
        from app.database.db import initialize_database
        from app.llm.model_factory import get_chat_model
        from app.graph.workflow import build_graph
        from langgraph.checkpoint.sqlite import SqliteSaver
        from app.knowledge.runtime import RetrievalRuntime
        initialize_database()
        get_chat_model()
        data = ROOT/'data'
        data.mkdir(exist_ok=True)
        if RetrievalRuntime.from_env().hybrid:
            from app.knowledge.vector_index import VectorIndex
            from app.knowledge.repository import JsonKnowledgeRepository
            docs = [d.model_dump(mode='json') for d in JsonKnowledgeRepository().get_published()]
            VectorIndex(data/'knowledge_vectors.db').search('IT support',docs)
        with SqliteSaver.from_conn_string(str(data/'api_checkpoints.db')) as saver:
            saver.setup()
            app.state.service = ConversationService(build_graph(checkpointer=saver),SecureStore(data/'api_sessions.db'))
            app.state.receipts = Receipts(app.state.service.store.path)
            reconcile_expired()
            task=asyncio.create_task(expiry_loop())
            try: yield
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError): await task
    app = FastAPI(title='ITAssist Local API',version='3B.0',lifespan=lifespan)
    from app.observability.middleware import TraceMiddleware
    from app.security.request_limits import RequestLimits
    app.add_middleware(RequestLimits)
    app.add_middleware(TraceMiddleware)
    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse(status_code=422,content={"detail":"Invalid request"})
    @app.exception_handler(SessionNotFound)
    async def missing(request, exc):
        return JSONResponse(status_code=404,content={'detail':'Resource not found'})
    @app.exception_handler(Exception)
    async def failure(request, exc):
        logging.getLogger(__name__).error('API operation failed: %s',type(exc).__name__)
        return JSONResponse(status_code=500,content={'detail':'Operation failed; verify status before retrying.'})
    def svc(request: Request):
        return request.app.state.service
    def owned(session_id: str, x_session_token: str = Header(...,max_length=256), s=Depends(svc)):
        return s.store.verify(session_id,x_session_token)
    @app.get('/health/live')
    def live(): return {'status':'live'}
    @app.get('/health/ready')
    def ready(request: Request):
        if not hasattr(request.app.state,'service'): raise HTTPException(503,'Not ready')
        return {'status':'ready'}
    @app.post('/api/v1/sessions',status_code=201,response_model=SessionCreated)
    def create(body: Login | None = None,s=Depends(svc)):
        if isinstance(s.store,SecureStore):
            if body is None: raise HTTPException(401,"Login required")
            limiter.admit()
            sid,token=s.store.login(body.employee_id.strip().upper(),body.password)
        else: sid, token=s.store.create()
        return SessionCreated(session_id=sid,session_token=token)
    def identity(session_id: str,x_session_token: str = Header(...,max_length=256),s=Depends(svc)):
        return s.store.authenticate(session_id,x_session_token) if isinstance(s.store,SecureStore) else None
    @app.get("/api/v1/sessions/{session_id}/identity")
    def whoami(p=Depends(identity)):
        return {"employee_id":p.employee_id,"role":p.role} if p else {}
    @app.post("/api/v1/sessions/{session_id}/logout")
    def logout(sid=Depends(owned),s=Depends(svc)):
        if isinstance(s.store,SecureStore): s.store.revoke(sid)
        return {"status":"revoked"}
    @app.get('/api/v1/sessions/{session_id}',response_model=Turn)
    def state(sid=Depends(owned),s=Depends(svc)):
        with s.lock: return public(s.state(sid))
    @app.post('/api/v1/sessions/{session_id}/messages',response_model=Turn)
    def message(body: Message,request: Request,idempotency_key: str | None = Header(None,min_length=1,max_length=128,pattern=r"^[A-Za-z0-9_-]+$"),sid=Depends(owned),s=Depends(svc),p=Depends(identity)):
        if body.message.startswith('/') and body.message.lower()!='/cancel':
            raise HTTPException(400,'Use the dedicated approval endpoints')
        token=principal.set(p)
        try:
            with local_execution() if service is not None and p is None else nullcontext():
                return request.app.state.receipts.execute(sid,idempotency_key,["message",body.message],lambda: public(s.message(sid,body.message)))
        finally: principal.reset(token)
    @app.get('/api/v1/sessions/{session_id}/approvals')
    def approvals(sid=Depends(owned),s=Depends(svc),p=Depends(identity)):
        from app.database.approval_repository import ApprovalRepository
        with s.lock:
            internal=s.state(sid).get('session_id')
            if not internal: return []
            return [{'approval_id':a.approval_id,'existing_ticket_id':a.existing_ticket_id,'expires_at':a.expires_at} for a in ApprovalRepository().list_pending(session_id=internal) if p is None or a.employee_id == p.employee_id]
    @app.post('/api/v1/sessions/{session_id}/approvals/{approval_id}/{action}',response_model=Turn)
    def decision(approval_id: str,action: str,request: Request,idempotency_key: str | None = Header(None,min_length=1,max_length=128,pattern=r"^[A-Za-z0-9_-]+$"),sid=Depends(owned),s=Depends(svc),p=Depends(identity)):
        if action not in ('approve','reject'): raise HTTPException(400,'Invalid action')
        if p and p.role not in ("support","admin"): raise HTTPException(403,"Approval permission required")
        token=principal.set(p)
        try:
            with local_execution() if service is not None and p is None else nullcontext():
                return request.app.state.receipts.execute(sid,idempotency_key,["decision",approval_id,action],lambda: public(s.approval(sid,approval_id,action)))
        finally: principal.reset(token)
    
    @app.get(
        '/api/v1/sessions/{session_id}/'
        'approvals/{approval_id}/audit'
    )
    def audit(
        approval_id: str,
        sid=Depends(owned),
        s=Depends(svc),
        p=Depends(identity)
    ):
        from app.database.approval_repository import (
            ApprovalRepository,
            ApprovalRepositoryError
        )

        with s.lock:

            try:

                repo = ApprovalRepository()

                if p is not None:

                    # Authenticated historical access.
                    # No active conversation state required.
                    record = repo.get_by_id_for_employee(
                        approval_id=approval_id,
                        employee_id=p.employee_id
                    )

                    if (
                        record is None
                        or record.employee_id != p.employee_id
                    ):
                        raise SessionNotFound()

                    audit_session_id = record.session_id

                else:

                    # Preserve legacy session-scoped access.
                    internal = s.state(sid).get(
                        'session_id'
                    )

                    if not internal:
                        raise SessionNotFound()

                    audit_session_id = internal

                return repo.get_audit_history(
                    approval_id=approval_id,
                    session_id=audit_session_id
                )

            except ApprovalRepositoryError:
                raise SessionNotFound() from None
    @app.get('/api/v1/sessions/{session_id}/diagnostics')
    def diagnostics(sid=Depends(owned),s=Depends(svc)):
        with s.lock:
            state=s.state(sid)
            result=state.get('tool_result') or {}
            out={k:state.get(k) for k in ('request_id','request_status','intent','assigned_agent','supervisor_action','supervisor_route','error_code')}
            out['execution_history']=[{k:e.get(k) for k in ('request_id','node','status','timestamp')} for e in state.get('execution_history',[]) if e.get('request_id')==state.get('request_id')]
            if state.get('intent')=='knowledge_search' and result.get('tool')=='knowledge_search':
                meta=result.get('metadata') or {}
                out['retrieval']={k:meta.get(k) for k in ('status','retrieval_method','result_count','execution_time_ms')}
                out['articles']=[{k:a.get(k) for k in ('article_id','title','relevance_score','query_coverage','matched_terms','unmatched_terms','version','source')} for a in result.get('results',[])]
            return out
    @app.get('/api/v1/sessions/{session_id}/knowledge')
    def knowledge(sid=Depends(owned)):
        from app.knowledge.repository import JsonKnowledgeRepository
        return [d.model_dump(mode='json',include={'article_id','title','category','content','version','source'}) for d in JsonKnowledgeRepository().get_published()]
    @app.get('/api/v1/sessions/{session_id}/settings')
    def settings(sid=Depends(owned)):
        from app.llm.model_factory import get_active_provider
        from app.knowledge.runtime import RetrievalRuntime
        return {'provider':get_active_provider(),'retrieval':RetrievalRuntime.from_env().model_dump()}
    def admin(p=Depends(identity)):
        if p is None or p.role != 'admin': raise HTTPException(403,'Administrator required')
        return p
    @app.get('/api/v1/sessions/{session_id}/analytics')
    def analytics(hours: int=24,p=Depends(admin)):
        from app.observability.store import Store, summarize
        if not 1<=hours<=720: raise HTTPException(422,'Invalid window')
        try: rows,truncated=(telemetry_store if telemetry_store is not None else Store()).rows(hours)
        except (OSError, sqlite3.Error): raise HTTPException(503,'Telemetry unavailable')
        return {**summarize(rows),'truncated':truncated,'traces':list(dict.fromkeys(r['trace_id'] for r in rows if r['event']=='conversation.turn.finished'))[:100]}
    @app.get('/api/v1/sessions/{session_id}/analytics/{trace_id}')
    def trace(trace_id: str,p=Depends(admin)):
        import re
        from app.observability.store import Store
        if not re.fullmatch('[0-9a-f]{32}',trace_id): raise HTTPException(422,'Invalid trace')
        try: rows,truncated=(telemetry_store if telemetry_store is not None else Store()).rows(720,trace_id)
        except (OSError, sqlite3.Error): raise HTTPException(503,'Telemetry unavailable')
        return {'events':rows,'truncated':truncated}
    return app
app=create_app()
