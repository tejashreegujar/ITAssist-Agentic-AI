from enum import Enum
from datetime import datetime
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)

from app.approvals.contracts import ApprovalStatus


class TicketOperation(str, Enum):

    LOOKUP = "ticket_lookup"
    CREATE = "ticket_creation"


class TicketCategory(str, Enum):

    VPN = "VPN"
    EMAIL = "Email"
    HARDWARE = "Hardware"
    SOFTWARE = "Software"
    NETWORK = "Network"
    ACCESS = "Access"
    SECURITY = "Security"
    GENERAL = "General"


class TicketPriority(str, Enum):

    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class TicketResultStatus(str, Enum):

    SUCCESS = "success"
    NOT_FOUND = "not_found"
    DUPLICATE = "duplicate"
    INVALID_REQUEST = "invalid_request"
    VALIDATION_FAILED = "validation_failed"
    APPROVAL_REQUIRED = "approval_required"
    FAILED = "failed"


# ==============================================
# TICKET REQUEST
# ==============================================

class TicketRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    request_id: str = Field(
        min_length=1,
        max_length=100
    )

    operation: TicketOperation

    # Phase 7.6 C
    session_id: str | None = Field(
        default=None,
        max_length=100
    )

    employee_id: str | None = None

    ticket_id: str | None = None

    issue: str | None = Field(
        default=None,
        max_length=4000
    )

    category: TicketCategory = TicketCategory.GENERAL

    priority: TicketPriority = TicketPriority.MEDIUM

    @field_validator("employee_id", "ticket_id")
    @classmethod
    def normalize_identifier(cls, value):

        if value is None:
            return None

        return value.strip().upper() or None

    @field_validator("session_id")
    @classmethod
    def normalize_session_id(cls, value):

        if value is None:
            return None

        return value.strip() or None


# ==============================================
# TICKET CLASSIFICATION
# ==============================================

class TicketClassification(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    category: TicketCategory

    priority: TicketPriority

    confidence: float = Field(
        ge=0,
        le=1
    )

    reason: str

    classification_method: str = "rule_based"


# ==============================================
# TICKET RESULT
# ==============================================

class TicketResult(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    request_id: str

    operation: TicketOperation

    status: TicketResultStatus

    message: str

    ticket_id: str | None = None

    employee_id: str | None = None

    data: dict[str, Any] = Field(
        default_factory=dict
    )

    classification: TicketClassification | None = None

    created: bool = False

    duplicate_detected: bool = False

    # Phase 7.5 - Preserve idempotency

    idempotency_replayed: bool = False

    # Phase 7.6 C - Approval metadata

    approval_required: bool = False

    approval_id: str | None = None

    approval_status: ApprovalStatus | None = None

    approval_expires_at: datetime | None = None

    existing_ticket_id: str | None = None

    match_type: str | None = None

    similarity_score: float = Field(
        default=0.0,
        ge=0,
        le=1,
        allow_inf_nan=False
    )

    execution_time_ms: float = Field(
        default=0.0,
        ge=0
    )

    error_code: str | None = None

    @property
    def success(self) -> bool:

        return self.status == TicketResultStatus.SUCCESS

    @property
    def awaiting_approval(self) -> bool:

        return (
            self.status
            == TicketResultStatus.APPROVAL_REQUIRED
            and self.approval_required
            and self.approval_status
            == ApprovalStatus.PENDING
        )