"""Explicit recovery from durable approval identity, without a graph checkpoint."""
from app.security.identity import allowed, can_approve
from app.database.approval_repository import ApprovalRepository
from app.approvals.contracts import ApprovalStatus
from app.approvals.execution import execute_approved

def recover_approval(*, approval_id, session_id, request_id):
    repo = ApprovalRepository()
    current = repo.get_by_id(approval_id=approval_id, session_id=session_id)
    if current is None or current.request_id != request_id:
        raise ValueError('Approval ownership or request mismatch')
    if not can_approve() or not allowed(current.employee_id):
        raise PermissionError("Approval recovery not authorized")
    repo.expire_pending(session_id=session_id)
    current = repo.get_by_id(approval_id=approval_id, session_id=session_id)
    result = None
    if current.status == ApprovalStatus.APPROVED:
        result = execute_approved(approval_id=approval_id, session_id=session_id, request_id=request_id)
    return {'approval_id': approval_id, 'status': current.status.value, 'execution': result}
