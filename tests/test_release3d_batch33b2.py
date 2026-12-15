import pytest
from types import SimpleNamespace
from datetime import datetime, timezone
from unittest.mock import Mock
from app.security import identity
from app.approvals.command_service import handle_command

@pytest.mark.parametrize("role", ["employee", "support", "admin"])
def test_approval_listing_ownership(role):
    token = identity.principal.set(identity.Principal("EMP1024", role))
    try:
        repo = Mock()
        repo.list_pending.return_value = [
            SimpleNamespace(employee_id="EMP1024", approval_id="APR-OWN", existing_ticket_id="TKT-OWN", expires_at=datetime.now(timezone.utc)),
            SimpleNamespace(employee_id="EMP1025", approval_id="APR-OTHER", existing_ticket_id="TKT-OTHER", expires_at=datetime.now(timezone.utc)),
        ]
        result = handle_command("/approvals", {"session_id": "SES-1"}, repo)
        assert "APR-OWN" in result.message
        assert "APR-OTHER" not in result.message
        assert "TKT-OTHER" not in result.message
    finally:
        identity.principal.reset(token)

def test_approval_listing_only_foreign():
    token = identity.principal.set(identity.Principal("EMP1024", "employee"))
    try:
        repo = Mock()
        repo.list_pending.return_value = [SimpleNamespace(employee_id="EMP1025")]
        result = handle_command("/approvals", {"session_id": "SES-1"}, repo)
        assert result.message == "No unexpired pending approvals."
    finally:
        identity.principal.reset(token)
