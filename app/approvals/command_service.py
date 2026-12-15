"""Local CLI approval commands. No LLM or ticket creation is involved."""
from dataclasses import dataclass
from app.security.identity import actor, allowed, can_approve, has_execution_identity
from app.approvals.contracts import ApprovalAction, ApprovalCommand, ApprovalStatus
from app.database.approval_repository import ApprovalRepository
from app.approvals.lifecycle import ApprovalLifecycleError
from app.database.approval_repository import ApprovalRepositoryError


@dataclass(frozen=True)
class CommandOutcome:
    message: str
    updates: dict | None = None


def handle_command(query, state, repository=None):
    """Return None for ordinary chat; use checkpoint identity, never user text."""
    command = query.strip().split(maxsplit=1)
    command = command[0].lower() if command else ''
    if command in ('/approve', '/reject') and not can_approve():
        return CommandOutcome('Approval permission required.')
    if not has_execution_identity():
        if command in ('/approve', '/reject', '/approvals', '/cancel') or state.get('approval_required') or state.get('approval_status') in ('pending', 'approved'):
            return CommandOutcome('Execution identity required.')
        return None
    if repository is None:
        return _handle_live(query, state)
    parts = query.strip().split()
    if not parts:
        return None
    command = parts[0].lower()
    pending = (state.get('request_status') == 'awaiting_approval'
               or state.get('approval_required') is True
               or state.get('approval_status') == 'pending')
    if command == '/cancel' and not pending:
        return None
    if command not in ('/approvals', '/approve', '/reject', '/cancel') and not pending:
        return None
    if command not in ('/approvals', '/approve', '/reject', '/cancel'):
        if state.get('approval_status') != 'approved':
            return None
        return CommandOutcome('Approval recorded. Ticket execution is not yet available.')
    if len(parts) != (2 if command in ('/approve', '/reject') else 1):
        return CommandOutcome('Usage: /approvals, /approve APR-ID, /reject APR-ID, /cancel')
    session = state.get('session_id')
    if not session:
        return CommandOutcome('No active approval session.')
    repo = repository if repository is not None else ApprovalRepository()
    try:
        if command == '/approvals':
            items = repo.list_pending(session_id=session)
            items = [a for a in items if allowed(a.employee_id)]
            return CommandOutcome('\n'.join(f'{a.approval_id} | {a.existing_ticket_id} | {a.expires_at.isoformat()}' for a in items) or 'No unexpired pending approvals.')
        approval_id = state.get('approval_id')
        if not pending or not approval_id or (len(parts) == 2 and parts[1].upper() != approval_id.upper()):
            return CommandOutcome('No matching active approval in this conversation.')
        current = repo.get_by_id(approval_id=approval_id, session_id=session)
        if current is None or current.request_id != state.get('request_id'):
            return CommandOutcome('Approval could not be reconciled. No action taken.')
        if not allowed(current.employee_id):
            return CommandOutcome("Approval permission required.")
        action = {'/approve': ApprovalAction.APPROVE, '/reject': ApprovalAction.REJECT, '/cancel': ApprovalAction.CANCEL}[command]
        if current.status == ApprovalStatus.PENDING:
            current = repo.apply_decision(ApprovalCommand(approval_id=approval_id, action=action, actor_id=actor()), session_id=session)
        status = current.status.value
        approved = current.status == ApprovalStatus.APPROVED
        message = f'Approval {approval_id}: {status}. '
        message += 'Ticket execution is not yet available; no new ticket was created by this command.' if approved else 'No new ticket was created by this command.'
        return CommandOutcome(message, {
            'approval_status': status, 'approval_required': False,
            'request_status': 'awaiting_approval' if approved else ('cancelled' if status == 'cancelled' else 'completed'),
            'pending_intent': 'ticket_creation' if approved else None,
            'request_completed_at': None if approved else current.decided_at.isoformat(),
            'error': None, 'error_code': None, 'tool_result': None,
            'final_response': message,
        })
    except (ApprovalRepositoryError, ApprovalLifecycleError, ValueError):
        return CommandOutcome('Approval operation could not be completed. Verify its status before retrying.')


def _handle_live(query, state):
    from app.approvals.recovery import recover_approval
    from app.graph.approval_state import has_pending_approval
    from datetime import datetime, timezone
    repo = ApprovalRepository()
    session = state.get('session_id')
    aid = state.get('approval_id')
    if session and aid and has_pending_approval(state):
        current = repo.get_by_id(approval_id=aid, session_id=session)
        if current is None or current.request_id != state.get('request_id'):
            return CommandOutcome('Approval reconciliation required. No operation performed.')
        if not allowed(current.employee_id):
            return CommandOutcome('Approval permission required.')
        if current.status == ApprovalStatus.APPROVED and not can_approve():
            return CommandOutcome('Approval permission required.')
        repo.expire_pending(session_id=session)
        current = repo.get_by_id(approval_id=aid, session_id=session)
        if current.status == ApprovalStatus.PENDING:
            outcome = handle_command(query, state, repo)
            if not outcome or not outcome.updates or outcome.updates.get('approval_status') != 'approved':
                return outcome
            current = repo.get_by_id(approval_id=aid, session_id=session)
        if current.status == ApprovalStatus.APPROVED:
            result = recover_approval(approval_id=aid, session_id=session, request_id=current.request_id)["execution"]
            message = ('Ticket created: ' if result['created'] else 'New duplicate detected; no ticket created. Existing ticket: ') + result['ticket_id']
        else:
            message = f'Approval {aid}: {current.status.value}. No new ticket created.'
        return CommandOutcome(message, {'approval_required': False, 'approval_status': current.status.value, 'request_status': 'cancelled' if current.status == ApprovalStatus.CANCELLED else 'completed', 'request_completed_at': datetime.now(timezone.utc).isoformat(), 'pending_intent': None, 'error': None, 'error_code': None, 'tool_result': None, 'final_response': message})
    return handle_command(query, state, repo)


