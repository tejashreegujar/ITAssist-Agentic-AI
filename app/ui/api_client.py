"""Local-only API client; never retry a mutation automatically."""
import re
import os
from uuid import uuid4
import httpx
from pydantic import BaseModel, SecretStr, ValidationError, TypeAdapter

class Session(BaseModel):
    session_id: str
    session_token: SecretStr

class Turn(BaseModel):
    response: str | None = None
    request_id: str | None = None
    request_status: str | None = None
    intent: str | None = None
    approval_id: str | None = None
    approval_status: str | None = None
    error_code: str | None = None

class Pending(BaseModel):
    approval_id: str
    existing_ticket_id: str
    expires_at: str

class ApiError(RuntimeError):
    pass

class Client:
    def __init__(self, transport=None):
        self.transport=transport
    def call(self, method, path, session=None, body=None, schema=None, key=None):
        headers={}
        if key: headers["Idempotency-Key"]=key
        if session:
            headers['X-Session-Token']=session.session_token.get_secret_value()
        try:
            with httpx.Client(base_url=os.getenv('ITASSIST_API_URL', 'http://127.0.0.1:8000'),timeout=httpx.Timeout(180,connect=3),trust_env=False,transport=self.transport) as c:
                r=c.request(method,path,headers=headers,json=body)
            if r.status_code >= 300:
                operation = method.upper()
                resource = re.sub(
                    r"SES-[a-f0-9]{32}",
                    "{session_id}",
                    path
                )
                resource = re.sub(
                    r"APR-[A-Za-z0-9]+",
                    "{approval_id}",
                    resource
                )

                raise ApiError(
                    f"API returned HTTP {r.status_code}. "
                    f"Operation: {operation} {resource}. "
                    "Check session and request state before retrying."
                )
            data=r.json()
            return TypeAdapter(schema).validate_python(data) if schema else data
        except (httpx.HTTPError,ValueError,ValidationError):
            raise ApiError('API unavailable or invalid response. A submitted operation may have completed; refresh state before retrying.') from None
    @staticmethod
    def path(session):
        if not re.fullmatch(r'SES-[a-f0-9]{32}',session.session_id):
            raise ApiError('Invalid session ID.')
        return '/api/v1/sessions/'+session.session_id
    def health(self):
        return self.call('GET','/health/ready',schema=dict)
    def create(self):
        return self.call('POST','/api/v1/sessions',schema=Session)
    def login(self,employee_id,password):
        return self.call("POST","/api/v1/sessions",body={"employee_id":employee_id,"password":password},schema=Session)
    def logout(self,s):
        return self.call("POST",self.path(s)+"/logout",s)
    def state(self,s):
        return self.call('GET',self.path(s),s,schema=Turn)
    def message(self,s,text):
        return self.call('POST',self.path(s)+'/messages',s,{'message':text},Turn,key=uuid4().hex)
    def pending(self,s):
        return self.call('GET',self.path(s)+'/approvals',s,schema=list[Pending])
    def approval_path(self,s,aid):
        if not re.fullmatch(r'APR-[A-Za-z0-9]+',aid): raise ApiError('Invalid approval ID.')
        return self.path(s)+'/approvals/'+aid
    def decide(self,s,aid,action):
        if action not in ('approve','reject'): raise ApiError('Invalid action.')
        return self.call('POST',self.approval_path(s,aid)+'/'+action,s,schema=Turn,key=uuid4().hex)
    def audit(self,s,aid):
        return self.call('GET',self.approval_path(s,aid)+'/audit',s,schema=list[dict])
    def details(self,s,kind):
        if kind not in ('diagnostics','knowledge','settings'): raise ApiError('Invalid resource.')
        return self.call('GET',self.path(s)+'/'+kind,s,schema=list[dict] if kind=='knowledge' else dict)
