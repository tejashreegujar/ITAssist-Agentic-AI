"""Local identity store; legacy anonymous sessions are not accepted."""
import hashlib, secrets, sqlite3, re
from contextlib import closing, contextmanager
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from contextvars import ContextVar
from app.application.session_service import SessionStore, SessionNotFound

@dataclass(frozen=True)
class Principal:
    employee_id: str
    role: str

principal = ContextVar('itassist_principal', default=None)

_local_execution = ContextVar('itassist_local_execution', default=False)

@contextmanager
def local_execution():
    """Explicit trusted process boundary; never select from user input."""
    token = _local_execution.set(True)
    try:
        yield
    finally:
        _local_execution.reset(token)

def has_execution_identity():
    p = principal.get()
    return _local_execution.get() if p is None else p.role in ('employee', 'support', 'admin')

def allowed(employee_id):
    p = principal.get()
    return has_execution_identity() and (p is None or p.employee_id == str(employee_id).strip().upper())

def can_approve():
    p = principal.get()
    return has_execution_identity() and (p is None or p.role in ('support', 'admin'))

def actor():
    p = principal.get()
    if not has_execution_identity():
        raise PermissionError('Execution identity required')
    return p.employee_id if p else 'LOCAL_CLI'

class SecureStore(SessionStore):
    def __init__(self,path):
        super().__init__(path)
        with closing(sqlite3.connect(path)) as c, c:
            c.execute('CREATE TABLE IF NOT EXISTS identities (employee_id TEXT PRIMARY KEY, role TEXT NOT NULL, salt TEXT NOT NULL, password_hash TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS secure_sessions (id TEXT PRIMARY KEY, employee_id TEXT NOT NULL, token_hash TEXT NOT NULL, expires_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)')
    @staticmethod
    def password_hash(password,salt):
        return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
    def provision(self, employee_id, role, password):
        employee_id = employee_id.strip().upper()

        # 1. Validate employee ID
        if not re.fullmatch(r'EMP[0-9]+', employee_id):
            raise ValueError("Invalid employee ID format.")

        # 2. Validate role
        if role not in ('employee', 'support', 'admin'):
            raise ValueError("Invalid identity role.")

        # 3. Validate password length
        if not 12 <= len(password) <= 128:
            raise ValueError(
                f"Invalid password length: {len(password)} characters. "
                "Password must contain between 12 and 128 characters."
            )

        # 4. Generate cryptographically secure salt
        salt = secrets.token_hex(16)

        # 5. Hash the password using scrypt
        password_hash = self.password_hash(password, salt)

        # 6. Persist the identity transactionally
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute(
                """
                INSERT INTO identities
                (
                    employee_id,
                    role,
                    salt,
                    password_hash
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    employee_id,
                    role,
                    salt,
                    password_hash
                )
            )
    def login(self,employee_id,password):
        with closing(sqlite3.connect(self.path)) as c,c:
            row=c.execute('SELECT role,salt,password_hash FROM identities WHERE employee_id=?',(employee_id,)).fetchone()
            candidate=self.password_hash(password,row[1] if row else '00'*16)
            if not row or not secrets.compare_digest(candidate,row[2]): raise SessionNotFound()
            from uuid import uuid4
            sid,token='SES-'+uuid4().hex,secrets.token_urlsafe(32)
            c.execute('INSERT INTO secure_sessions VALUES (?,?,?,?,0)',(sid,employee_id,self.digest(token),(datetime.now(timezone.utc)+timedelta(hours=8)).isoformat()))
            return sid,token
    def create(self):
        raise SessionNotFound()
    def authenticate(self,sid,token):
        with closing(sqlite3.connect(self.path)) as c:
            row=c.execute('SELECT s.employee_id,i.role,s.token_hash,s.expires_at,s.revoked FROM secure_sessions s JOIN identities i ON i.employee_id=s.employee_id WHERE s.id=?',(sid,)).fetchone()
        if not row or row[4] or datetime.now(timezone.utc)>=datetime.fromisoformat(row[3]) or not secrets.compare_digest(row[2],self.digest(token)):
            raise SessionNotFound()
        return Principal(row[0],row[1])
    def verify(self,sid,token):
        self.authenticate(sid,token)
        return sid
    def revoke(self,sid):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('UPDATE secure_sessions SET revoked=1 WHERE id=?',(sid,))
