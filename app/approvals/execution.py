"""Execute an approved request exactly once, using the stored payload."""
import json
from app.security.identity import allowed, can_approve
from app.database.db import get_connection
from app.database.approval_repository import ApprovalRepository
from app.database.employee_repository import get_employee
from app.database.ticket_repository import _get_unresolved_tickets, _find_exact_duplicate, insert_ticket
from app.tickets.duplicate_detector import DuplicateDetector
from app.approvals.contracts import ApprovalStatus


def execute_approved(*, approval_id, session_id, request_id):
    with get_connection(immediate=True) as conn:
        approval = ApprovalRepository()._find_by_id(conn, approval_id)
        if not approval or approval.session_id != session_id or approval.request_id != request_id or approval.status != ApprovalStatus.APPROVED:
            raise ValueError('Approved request ownership or status mismatch.')

        if not can_approve() or not allowed(approval.employee_id):
            raise PermissionError("Approval execution not authorized")

        row = conn.execute('SELECT result_json FROM approval_executions WHERE approval_id=?', (approval_id,)).fetchone()
        if row:
            return json.loads(row[0])
        if not get_employee(approval.employee_id):
            raise ValueError('Employee no longer exists.')
        exact = _find_exact_duplicate(conn, approval.employee_id, approval.issue)
        candidates = _get_unresolved_tickets(conn, approval.employee_id)
        # Approval permits only the reviewed candidate, never a new duplicate.
        other = [t for t in candidates if t['ticket_id'] != approval.existing_ticket_id]
        duplicate = DuplicateDetector().detect(employee_id=approval.employee_id, issue=approval.issue, existing_tickets=other)
        if exact or duplicate.duplicate_detected:
            ticket = exact or duplicate.ticket
            result = {'created': False, 'ticket_id': ticket['ticket_id'], 'status': 'blocked_duplicate'}
        else:
            ticket_id, _ = insert_ticket(conn, approval.employee_id, approval.issue, approval.category, approval.priority)
            result = {'created': True, 'ticket_id': ticket_id, 'status': 'created'}
        conn.execute('INSERT INTO approval_executions VALUES (?,?)', (approval_id, json.dumps(result)))
        return result
