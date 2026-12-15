import sqlite3
from datetime import datetime, timedelta, timezone
from contextlib import closing
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from app.security.request_limits import RequestLimits
from app.security.identity import SecureStore
from app.application.session_service import SessionNotFound


def client(limit=120):
    app = FastAPI()
    app.add_middleware(RequestLimits, max_bytes=16, limit=limit)
    @app.post('/api/v1/test')
    async def echo(request: Request):
        return {'size': len(await request.body())}
    @app.get('/health/live')
    def health():
        return {'status': 'live'}
    return TestClient(app)


def test_body_boundary():
    with client() as c:
        assert c.post('/api/v1/test', content=b'x'*16).json() == {'size': 16}
        assert c.post('/api/v1/test', content=b'x'*17).status_code == 413


def test_chunked_body():
    with client() as c:
        assert c.post('/api/v1/test', content=iter([b'x'*9,b'y'*9])).status_code == 413


def test_rate_limit_and_health():
    with client(2) as c:
        for _ in range(2):
            assert c.post('/api/v1/test', content=b'x').status_code == 200
        response = c.post('/api/v1/test', content=b'x')
        assert response.status_code == 429
        assert response.headers['Retry-After'] == '60'
        assert c.get('/health/live').status_code == 200


@pytest.mark.parametrize('mode', ['expired', 'revoked', 'wrong_token'])
def test_session_rejection(tmp_path, mode):
    store = SecureStore(tmp_path / 'sessions.db')
    store.provision('EMP1024', 'employee', 'SyntheticPassword123!')
    sid, token = store.login('EMP1024', 'SyntheticPassword123!')
    assert store.authenticate(sid, token).employee_id == 'EMP1024'
    if mode == 'expired':
        with closing(sqlite3.connect(store.path)) as conn, conn:
            conn.execute('UPDATE secure_sessions SET expires_at=? WHERE id=?',
                         ((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(), sid))
    elif mode == 'revoked':
        store.revoke(sid)
    else:
        token = 'wrong-token'
    with pytest.raises(SessionNotFound):
        store.authenticate(sid, token)
