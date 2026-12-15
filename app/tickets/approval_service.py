import logging
from app.config import get_approval_expiration_minutes
from datetime import datetime, timezone

from app.approvals.contracts import (
    ApprovalDecision,
    ApprovalPolicyContext,
    ApprovalRequest
)

from app.approvals.policy import ApprovalPolicy

from app.approvals.lifecycle import (
    ApprovalLifecycleService
)

from app.database.approval_repository import (
    ApprovalRepository
)


logger = logging.getLogger(__name__)


class TicketApprovalError(RuntimeError):
    """Base exception for ticket approval orchestration."""


class ApprovalContextError(TicketApprovalError):
    """Missing or invalid approval context."""


class TicketApprovalService:
    """
    Coordinates approval policy evaluation,
    approval lifecycle and persistent registration.

    This service never creates a support ticket
    and never automatically approves a request.
    """

    VERSION = "1.0.0"

    def __init__(
        self,
        repository=None,
        policy=None,
        lifecycle=None
    ):

        self._repository = (
            repository
            if repository is not None
            else ApprovalRepository()
        )

        self._policy = (
            policy
            if policy is not None
            else ApprovalPolicy()
        )

        self._lifecycle = (
        lifecycle
        if lifecycle is not None
        else ApprovalLifecycleService(
            expiration_minutes=(
                get_approval_expiration_minutes()
            )
        )
    )

    @staticmethod
    def _validate_session(
        session_id: str | None
    ) -> str:

        if (
            not isinstance(session_id, str)
            or not session_id.strip()
            or len(session_id.strip()) > 100
        ):

            raise ApprovalContextError(
                "A valid session ID is required "
                "for approval registration."
            )

        return session_id.strip()

    @staticmethod
    def _validate_time(
        now: datetime | None = None
    ) -> datetime:

        current_time = (
            now
            if now is not None
            else datetime.now(timezone.utc)
        )

        if (
            not isinstance(current_time, datetime)
            or current_time.tzinfo is None
            or current_time.utcoffset() is None
        ):

            raise ApprovalContextError(
                "Approval timestamp must be "
                "timezone-aware."
            )

        return current_time.astimezone(
            timezone.utc
        )

    def register_duplicate_approval(
        self,
        *,
        request_id: str,
        session_id: str,
        employee_id: str,
        issue: str,
        category: str,
        priority: str,
        duplicate_detected: bool,
        match_type: str,
        existing_ticket_id: str,
        similarity_score: float,
        now: datetime | None = None
    ) -> ApprovalRequest:
        """
        Register an approval for a similarity duplicate.

        The approval repository guarantees that
        repeated registration of the same request
        does not create multiple approval records.
        """

        session_id = self._validate_session(
            session_id
        )

        current_time = self._validate_time(now)

        # ==========================================
        # 1. BUILD TRUSTED POLICY CONTEXT
        # ==========================================

        context = ApprovalPolicyContext(
            request_id=request_id,
            employee_id=employee_id,
            issue=issue,
            duplicate_detected=duplicate_detected,
            match_type=match_type,
            existing_ticket_id=existing_ticket_id,
            similarity_score=similarity_score
        )

        # ==========================================
        # 2. EVALUATE APPROVAL POLICY
        # ==========================================

        policy_result = self._policy.evaluate(
            context
        )

        if (
            policy_result.decision
            != ApprovalDecision.REQUIRE_APPROVAL
        ):

            raise ApprovalContextError(
                "The duplicate detection result "
                "does not qualify for human approval."
            )

        # ==========================================
        # 3. CREATE APPROVAL REQUEST
        # ==========================================

        approval = self._lifecycle.create_approval(
            context=context,
            policy_result=policy_result,
            session_id=session_id,
            category=category,
            priority=priority,
            now=current_time
        )

        # ==========================================
        # 4. PERSIST APPROVAL
        # ==========================================

        persisted = self._repository.create(
            approval
        )

        # ==========================================
        # 5. EXPIRE STALE PENDING APPROVALS
        # ==========================================

        self._repository.expire_pending(
            session_id=session_id,
            now=now
        )

        # Reload persisted state after expiration
        # handling. Never return a fabricated status.

        persisted = self._repository.get_by_id(
            approval_id=persisted.approval_id,
            session_id=session_id
        )

        if persisted is None:

            raise TicketApprovalError(
                "Persisted approval could not "
                "be retrieved."
            )

        # ==========================================
        # 6. SAFE STRUCTURED LOGGING
        # ==========================================

        logger.info(
            "Ticket approval registered. "
            "request_id=%s approval_id=%s status=%s",
            persisted.request_id,
            persisted.approval_id,
            persisted.status.value
        )

        return persisted