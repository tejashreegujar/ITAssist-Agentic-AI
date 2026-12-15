"""Persistent local capability-based session ownership."""
import hashlib
import secrets
import sqlite3
from contextlib import closing
from uuid import uuid4
from threading import RLock

class SessionNotFound(Exception): pass

class SessionStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as c, c:
            c.execute('CREATE TABLE IF NOT EXISTS api_sessions (id TEXT PRIMARY KEY, token_hash TEXT NOT NULL)')
    def create(self):
        sid, token = 'SES-'+uuid4().hex, secrets.token_urlsafe(32)
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute('INSERT INTO api_sessions VALUES (?,?)', (sid,self.digest(token)))
        return sid, token
    @staticmethod
    def digest(token):
        return hashlib.sha256(token.encode()).hexdigest()
    def verify(self, sid, token):
        with closing(sqlite3.connect(self.path)) as c:
            row = c.execute('SELECT token_hash FROM api_sessions WHERE id=?',(sid,)).fetchone()
        if not row or not secrets.compare_digest(row[0],self.digest(token)):
            raise SessionNotFound()
        return sid

class ConversationService:
    def __init__(self, graph, store, execute=None):
        from app.application.conversation_service import execute_turn
        self.graph, self.store = graph, store
        self.execute = execute or execute_turn
        self.lock = RLock()  # single-process serialization, including approvals
    def state(self, sid):
        return self.graph.get_state({'configurable':{'thread_id':'api-'+sid}}).values
    def message(self, sid, query):
        with self.lock:
            return self.execute(self.graph,'api-'+sid,query)
    def approval(self, sid, aid, action):
        with self.lock:
            state = self.state(sid)
            if state.get('approval_id') != aid or not state.get('session_id'):
                raise SessionNotFound()
            return self.message(sid, f'/{action} {aid}')
