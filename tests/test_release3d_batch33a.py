import pytest
from app.security import identity as i

@pytest.fixture
def untrusted():
    t=i._local_execution.set(False)
    p=i.principal.set(None)
    try: yield
    finally:
        i.principal.reset(p)
        i._local_execution.reset(t)

def test_missing_identity(untrusted):
    assert not i.allowed('EMP1024')
    assert not i.can_approve()
    with pytest.raises(PermissionError): i.actor()

def test_local_scope(untrusted):
    with i.local_execution():
        assert i.allowed('EMP1024') and i.can_approve()
        assert i.actor() == 'LOCAL_CLI'
    assert not i.allowed('EMP1024')

@pytest.mark.parametrize('role,approve',[('employee',False),('support',True),('admin',True),('unknown',False)])
def test_roles(untrusted,role,approve):
    with i.local_execution():
        t=i.principal.set(i.Principal('EMP1024',role))
        try:
            assert i.allowed('emp1024') == (role != 'unknown')
            assert not i.allowed('EMP1025')
            assert i.can_approve() == approve
        finally: i.principal.reset(t)

def test_no_identity_tools(untrusted,monkeypatch):
    from app.tools import ticket_lookup as l, ticket_creation as c
    def forbidden(*a,**k): pytest.fail('Unauthorized repository access')
    monkeypatch.setattr(l,'get_ticket',forbidden)
    monkeypatch.setattr(l,'get_employee',forbidden)
    monkeypatch.setattr(c,'get_employee',forbidden)
    assert not l.lookup_ticket('TKT123')['success']
    assert not l.lookup_employee_tickets('EMP1024')['success']
    assert not c.create_support_ticket('EMP1024','VPN failure')['success']

def test_employee_approval_denied(untrusted):
    from app.approvals.command_service import handle_command
    t=i.principal.set(i.Principal('EMP1024','employee'))
    try:
        assert handle_command('/approve APR-X',{}).message == 'Approval permission required.'
        assert handle_command('/reject APR-X',{}).message == 'Approval permission required.'
    finally: i.principal.reset(t)
