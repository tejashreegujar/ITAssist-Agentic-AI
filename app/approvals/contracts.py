from datetime import datetime
from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)


# ==============================================
# APPROVAL STATUS
# ==============================================

class ApprovalStatus(str, Enum):

    PENDING = "pending"

    APPROVED = "approved"

    REJECTED = "rejected"

    EXPIRED = "expired"

    CANCELLED = "cancelled"


# ==============================================
# APPROVAL ACTION
# ==============================================

class ApprovalAction(str, Enum):

    APPROVE = "approve"

    REJECT = "reject"

    CANCEL = "cancel"


# ==============================================
# APPROVAL TYPE
# ==============================================

class ApprovalType(str, Enum):

    SIMILARITY_DUPLICATE = "similarity_duplicate"


# ==============================================
# POLICY DECISION
# ==============================================

class ApprovalDecision(str, Enum):

    ALLOW = "allow"

    REQUIRE_APPROVAL = "require_approval"

    BLOCK = "block"


# ==============================================
# POLICY REASON
# ==============================================

class ApprovalReason(str, Enum):

    NO_DUPLICATE = "NO_DUPLICATE"

    EXACT_DUPLICATE = "EXACT_DUPLICATE"

    SIMILARITY_DUPLICATE = "SIMILARITY_DUPLICATE"

    INVALID_DUPLICATE_CONTEXT = (
        "INVALID_DUPLICATE_CONTEXT"
    )


# ==============================================
# POLICY INPUT
# ==============================================

class ApprovalPolicyContext(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True
    )

    request_id: str = Field(
        min_length=1,
        max_length=100
    )

    employee_id: str = Field(
        min_length=1,
        max_length=100
    )

    issue: str = Field(
        min_length=1,
        max_length=4000
    )

    duplicate_detected: bool = Field(
        default=False,
        strict=True
    )

    match_type: str = "none"

    similarity_score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False
    )

    existing_ticket_id: str | None = None

    @field_validator("employee_id")
    @classmethod
    def normalize_employee_id(cls, value):

        return value.strip().upper()

    @field_validator("match_type")
    @classmethod
    def normalize_match_type(cls, value):

        return value.strip().lower()

    @field_validator("existing_ticket_id")
    @classmethod
    def normalize_ticket_id(cls, value):

        if value is None:

            return None

        return value.strip().upper() or None


# ==============================================
# POLICY RESULT
# ==============================================

class ApprovalPolicyResult(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True
    )

    decision: ApprovalDecision

    reason: ApprovalReason

    message: str = Field(min_length=1)

    approval_required: bool = False

    approval_type: ApprovalType | None = None

    existing_ticket_id: str | None = None

    similarity_score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False
    )

    policy_version: str = "1.0.0"

    @model_validator(mode="after")
    def validate_decision(self):

        requires_approval = (
            self.decision
            == ApprovalDecision.REQUIRE_APPROVAL
        )

        if self.approval_required != requires_approval:

            raise ValueError(
                "Approval flag does not match decision."
            )

        if requires_approval:

            if self.approval_type is None:

                raise ValueError(
                    "Approval type is required."
                )

            if not self.existing_ticket_id:

                raise ValueError(
                    "Existing ticket ID is required."
                )

        elif self.approval_type is not None:

            raise ValueError(
                "Approval type is not applicable."
            )

        return self


# ==============================================
# PERSISTABLE APPROVAL REQUEST
# ==============================================

class ApprovalRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True
    )

    approval_id: str = Field(
        min_length=1,
        max_length=100
    )

    request_id: str = Field(
        min_length=1,
        max_length=100
    )

    session_id: str = Field(
        min_length=1,
        max_length=100
    )

    employee_id: str = Field(
        min_length=1,
        max_length=100
    )

    issue: str = Field(
        min_length=1,
        max_length=4000
    )

    category: str = Field(
        min_length=1,
        max_length=100
    )

    priority: str = Field(
        min_length=1,
        max_length=20
    )

    approval_type: ApprovalType

    status: ApprovalStatus = (
        ApprovalStatus.PENDING
    )

    existing_ticket_id: str = Field(
        min_length=1,
        max_length=100
    )

    similarity_score: float = Field(
        ge=0.0,
        le=1.0,
        allow_inf_nan=False
    )

    created_at: datetime

    expires_at: datetime

    decided_at: datetime | None = None

    decided_by: str | None = None

    decision_reason: str | None = Field(
        default=None,
        max_length=1000
    )

    policy_version: str = "1.0.0"

    @field_validator(
        "employee_id",
        "existing_ticket_id"
    )
    @classmethod
    def normalize_identifiers(cls, value):

        return value.strip().upper()

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, value):

        priority = value.strip().capitalize()

        if priority not in {
            "Low",
            "Medium",
            "High",
            "Critical"
        }:

            raise ValueError(
                "Invalid ticket priority."
            )

        return priority

    @field_validator(
        "created_at",
        "expires_at",
        "decided_at"
    )
    @classmethod
    def validate_timezone(cls, value):

        if value is None:

            return None

        if (
            value.tzinfo is None
            or value.utcoffset() is None
        ):

            raise ValueError(
                "Timezone-aware datetime required."
            )

        return value

    @model_validator(mode="after")
    def validate_lifecycle(self):

        if self.expires_at <= self.created_at:

            raise ValueError(
                "Expiration must be after creation."
            )

        if self.status == ApprovalStatus.PENDING:

            if any(
                value is not None
                for value in (
                    self.decided_at,
                    self.decided_by,
                    self.decision_reason
                )
            ):

                raise ValueError(
                    "Pending approval cannot have "
                    "decision metadata."
                )

            return self

        if self.decided_at is None:

            raise ValueError(
                "Terminal approval requires decided_at."
            )

        if not self.decided_by:

            raise ValueError(
                "Terminal approval requires decided_by."
            )

        if self.decided_at < self.created_at:

            raise ValueError(
                "Decision cannot precede creation."
            )

        if self.status == ApprovalStatus.EXPIRED:

            if self.decided_at < self.expires_at:

                raise ValueError(
                    "Approval cannot expire early."
                )

        elif self.decided_at >= self.expires_at:

            raise ValueError(
                "Approval decision occurred after expiration."
            )

        return self


# ==============================================
# HUMAN DECISION COMMAND
# ==============================================

class ApprovalCommand(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True
    )

    approval_id: str = Field(
        min_length=1,
        max_length=100
    )

    action: ApprovalAction

    actor_id: str = Field(
        min_length=1,
        max_length=100
    )

    reason: str | None = Field(
        default=None,
        max_length=1000
    )