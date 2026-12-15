from typing import Any

from app.approvals.contracts import ApprovalStatus
from app.tickets.contracts import (
    TicketResult,
    TicketResultStatus
)


class ApprovalStateError(ValueError):
    """Raised when approval state is inconsistent."""


def empty_approval_state() -> dict[str, Any]:
    """Return default approval state."""

    return {
        "approval_required": False,
        "approval_status": "not_required",
        "approval_id": None,
        "approval_expires_at": None,
        "existing_ticket_id": None,
        "similarity_score": 0.0,
        "match_type": None
    }


def build_approval_state(
    result: TicketResult
) -> dict[str, Any]:
    """Convert a ticket result into graph approval state."""

    if not isinstance(result, TicketResult):
        raise ApprovalStateError(
            "Invalid ticket result."
        )

    state = empty_approval_state()

    if result.status != TicketResultStatus.APPROVAL_REQUIRED:

        if result.approval_required:
            raise ApprovalStateError(
                "Inconsistent approval result."
            )

        return state

    if (
        result.approval_required is not True
        or result.approval_status != ApprovalStatus.PENDING
        or result.created
        or not result.duplicate_detected
        or not result.approval_id
        or not result.approval_expires_at
        or not result.existing_ticket_id
        or result.match_type != "similarity"
        or not 0 < result.similarity_score <= 1
    ):
        raise ApprovalStateError(
            "Invalid pending approval context."
        )

    expires_at = result.approval_expires_at

    if (
        expires_at.tzinfo is None
        or expires_at.utcoffset() is None
    ):
        raise ApprovalStateError(
            "Approval expiration must be timezone-aware."
        )

    return {
        "approval_required": True,
        "approval_status": result.approval_status.value,
        "approval_id": result.approval_id,
        "approval_expires_at": expires_at.isoformat(),
        "existing_ticket_id": result.existing_ticket_id,
        "similarity_score": result.similarity_score,
        "match_type": result.match_type
    }


def has_pending_approval(
    state: dict[str, Any]
) -> bool:
    """Detect pending approval state conservatively."""

    return (
        state.get("request_status") == "awaiting_approval"
        or state.get("approval_required") is True
        or state.get("approval_status") == "pending"
    )


def format_pending_approval(
    state: dict[str, Any]
) -> str:
    """Generate a deterministic approval response."""

    if not has_pending_approval(state):
        raise ApprovalStateError(
            "No pending approval exists."
        )

    approval_id = state.get("approval_id")
    existing_ticket_id = state.get("existing_ticket_id")
    expires_at = state.get("approval_expires_at")
    score = state.get("similarity_score", 0.0)

    if (
        not approval_id
        or not existing_ticket_id
        or not expires_at
        or type(score) not in (int, float)
        or not 0 < score <= 1
    ):
        return (
            "Your request is awaiting approval, but its "
            "approval details could not be recovered. "
            "No additional ticket will be created "
            "until the approval state is reconciled."
        )

    return (
        "Human approval required.\n\n"
        "A potentially matching unresolved ticket exists.\n\n"
        f"Existing Ticket ID: {existing_ticket_id}\n"
        f"Similarity: {score:.1%}\n"
        f"Approval ID: {approval_id}\n"
        f"Approval Expiration: {expires_at}\n\n"
        "Your request is awaiting approval.\n"
        "No new ticket has been created."
    )