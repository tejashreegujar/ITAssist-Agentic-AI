from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.approvals.contracts import (
    ApprovalAction,
    ApprovalCommand,
    ApprovalDecision,
    ApprovalPolicyContext,
    ApprovalPolicyResult,
    ApprovalRequest,
    ApprovalStatus
)


class ApprovalLifecycleError(ValueError):

    pass


class ApprovalLifecycleService:

    VERSION = "1.0.0"

    DEFAULT_EXPIRATION_MINUTES = 30

    TERMINAL_STATUSES = frozenset({
        ApprovalStatus.APPROVED,
        ApprovalStatus.REJECTED,
        ApprovalStatus.EXPIRED,
        ApprovalStatus.CANCELLED
    })

    def __init__(
        self,
        expiration_minutes: int = (
            DEFAULT_EXPIRATION_MINUTES
        )
    ):

        if (
            type(expiration_minutes) is not int
            or expiration_minutes <= 0
            or expiration_minutes > 1440
        ):

            raise ValueError(
                "Approval expiration must be "
                "between 1 and 1440 minutes."
            )

        self.expiration_minutes = (
            expiration_minutes
        )

    # ==========================================
    # CURRENT UTC TIME
    # ==========================================

    @staticmethod
    def _get_time(
        now: datetime | None = None
    ) -> datetime:

        value = (
            now
            if now is not None
            else datetime.now(timezone.utc)
        )

        if (
            not isinstance(value, datetime)
            or value.tzinfo is None
            or value.utcoffset() is None
        ):

            raise ValueError(
                "Timezone-aware datetime required."
            )

        return value.astimezone(timezone.utc)

    # ==========================================
    # GENERATE APPROVAL ID
    # ==========================================

    @staticmethod
    def generate_approval_id() -> str:

        return f"APR-{uuid4().hex.upper()}"

    # ==========================================
    # CREATE APPROVAL
    # ==========================================

    def create_approval(
        self,
        context: ApprovalPolicyContext,
        policy_result: ApprovalPolicyResult,
        session_id: str,
        category: str,
        priority: str,
        now: datetime | None = None
    ) -> ApprovalRequest:

        from app.approvals.policy import ApprovalPolicy

        # Re-evaluate the context rather than trusting
        # an unrelated or fabricated policy result.

        expected_result = ApprovalPolicy().evaluate(
            context
        )

        if policy_result != expected_result:

            raise ApprovalLifecycleError(
                "Policy result does not match "
                "the approval context."
            )

        if (
            policy_result.decision
            != ApprovalDecision.REQUIRE_APPROVAL
        ):

            raise ApprovalLifecycleError(
                "This request does not require approval."
            )

        created_at = self._get_time(now)

        expires_at = (
            created_at
            + timedelta(
                minutes=self.expiration_minutes
            )
        )

        return ApprovalRequest(
            approval_id=self.generate_approval_id(),

            request_id=context.request_id,

            session_id=session_id,

            employee_id=context.employee_id,

            issue=context.issue,

            category=category,

            priority=priority,

            approval_type=(
                policy_result.approval_type
            ),

            status=ApprovalStatus.PENDING,

            existing_ticket_id=(
                policy_result.existing_ticket_id
            ),

            similarity_score=(
                policy_result.similarity_score
            ),

            created_at=created_at,

            expires_at=expires_at,

            policy_version=(
                policy_result.policy_version
            )
        )

    # ==========================================
    # VALIDATED IMMUTABLE UPDATE
    # ==========================================

    @staticmethod
    def _update(
        approval: ApprovalRequest,
        **changes
    ) -> ApprovalRequest:

        values = approval.model_dump()

        values.update(changes)

        return ApprovalRequest.model_validate(
            values
        )

    # ==========================================
    # CHECK EXPIRATION
    # ==========================================

    def is_expired(
        self,
        approval: ApprovalRequest,
        now: datetime | None = None
    ) -> bool:

        current_time = self._get_time(now)

        if approval.status == ApprovalStatus.EXPIRED:

            return True

        if approval.status != ApprovalStatus.PENDING:

            return False

        return current_time >= approval.expires_at

    # ==========================================
    # EXPIRE APPROVAL
    # ==========================================

    def expire_if_required(
        self,
        approval: ApprovalRequest,
        now: datetime | None = None
    ) -> ApprovalRequest:

        current_time = self._get_time(now)

        if approval.status != ApprovalStatus.PENDING:

            return approval

        if not self.is_expired(
            approval,
            current_time
        ):

            return approval

        return self._update(
            approval,

            status=ApprovalStatus.EXPIRED,

            decided_at=current_time,

            decided_by="SYSTEM",

            decision_reason="Approval expired."
        )

    # ==========================================
    # APPLY HUMAN DECISION
    # ==========================================

    def apply_decision(
        self,
        approval: ApprovalRequest,
        command: ApprovalCommand,
        now: datetime | None = None
    ) -> ApprovalRequest:

        current_time = self._get_time(now)

        # Validate approval identity.

        if (
            command.approval_id
            != approval.approval_id
        ):

            raise ApprovalLifecycleError(
                "Approval ID does not match."
            )

        # Terminal approvals cannot transition again.

        if approval.status in self.TERMINAL_STATUSES:

            raise ApprovalLifecycleError(
                f"Approval is already "
                f"{approval.status.value}."
            )

        # Prevent invalid historical decisions.

        if current_time < approval.created_at:

            raise ApprovalLifecycleError(
                "Decision time precedes approval creation."
            )

        # Expiration takes precedence over approval.

        approval = self.expire_if_required(
            approval,
            current_time
        )

        if approval.status == ApprovalStatus.EXPIRED:

            return approval

        # Map the explicit command to a status.

        status_mapping = {
            ApprovalAction.APPROVE:
                ApprovalStatus.APPROVED,

            ApprovalAction.REJECT:
                ApprovalStatus.REJECTED,

            ApprovalAction.CANCEL:
                ApprovalStatus.CANCELLED
        }

        new_status = status_mapping[
            command.action
        ]

        return self._update(
            approval,

            status=new_status,

            decided_at=current_time,

            decided_by=command.actor_id,

            decision_reason=command.reason
        )