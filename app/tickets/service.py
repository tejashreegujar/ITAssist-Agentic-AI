import logging

from time import perf_counter

from pydantic import ValidationError

from app.tickets.contracts import (
    TicketRequest,
    TicketResult,
    TicketOperation,
    TicketResultStatus
)

from app.tickets.validator import TicketValidator
from app.tickets.classifier import TicketClassifier

from app.tools.ticket_creation import (
    create_support_ticket
)

from app.tools.ticket_lookup import (
    lookup_ticket,
    lookup_employee_tickets
)

from app.approvals.contracts import ApprovalStatus

from app.tickets.approval_service import (
    TicketApprovalService,
    ApprovalContextError
)

from app.database.approval_repository import (
    ApprovalConflictError,
    ApprovalOwnershipError
)


logger = logging.getLogger(__name__)


class TicketService:

    VERSION = "1.0.0"

    # ==============================================
    # CONSTRUCTOR
    # ==============================================

    def __init__(
        self,
        validator=None,
        classifier=None,
        creation_tool=None,
        lookup_tool=None,
        employee_lookup_tool=None,
        enable_idempotency=None,
        approval_service=None
    ):

        self._validator = (
            validator
            if validator is not None
            else TicketValidator()
        )

        self._classifier = (
            classifier
            if classifier is not None
            else TicketClassifier()
        )

        self._creation_tool = (
            creation_tool
            if creation_tool is not None
            else create_support_ticket
        )

        self._lookup_tool = (
            lookup_tool
            if lookup_tool is not None
            else lookup_ticket
        )

        self._employee_lookup_tool = (
            employee_lookup_tool
            if employee_lookup_tool is not None
            else lookup_employee_tickets
        )

        # Phase 7.5 - Persistent idempotency

        self._enable_idempotency = (
            creation_tool is None
            if enable_idempotency is None
            else enable_idempotency
        )

        # Phase 7.6 C - Human approval

        self._approval_service = (
            approval_service
            if approval_service is not None
            else TicketApprovalService()
        )

    # ==============================================
    # STANDARD RESULT BUILDER
    # ==============================================

    @staticmethod
    def _result(
        request,
        started_at,
        status,
        message,
        **kwargs
    ):

        return TicketResult(
            request_id=request.request_id,
            operation=request.operation,
            employee_id=request.employee_id,
            status=status,
            message=message,
            execution_time_ms=round(
                (perf_counter() - started_at) * 1000,
                2
            ),
            **kwargs
        )

    # ==============================================
    # MAIN EXECUTION ENTRY POINT
    # ==============================================

    def execute(
        self,
        request: TicketRequest
    ) -> TicketResult:

        started_at = perf_counter()

        try:

            # Validate the incoming request.

            validation = self._validator.validate(
                request
            )

            if not validation.valid:

                return self._result(
                    request,
                    started_at,
                    TicketResultStatus.VALIDATION_FAILED,
                    validation.message,
                    error_code=validation.error_code
                )

            # Ticket creation.

            if request.operation == TicketOperation.CREATE:

                return self._create(
                    request,
                    started_at
                )

            # Ticket lookup.

            if request.operation == TicketOperation.LOOKUP:

                return self._lookup(
                    request,
                    started_at
                )

            # Unsupported operation.

            return self._result(
                request,
                started_at,
                TicketResultStatus.INVALID_REQUEST,
                "Unsupported ticket operation.",
                error_code="UNSUPPORTED_TICKET_OPERATION"
            )

        except Exception as exc:

            # Safe production logging.

            logger.error(
                "Ticket operation failed. "
                "request_id=%s operation=%s "
                "error_type=%s",
                request.request_id,
                request.operation.value,
                type(exc).__name__
            )

            return self._result(
                request,
                started_at,
                TicketResultStatus.FAILED,
                "Unable to complete the ticket operation. "
                "Verify its status before retrying.",
                error_code="TICKET_OPERATION_FAILED"
            )

    # ==============================================
    # TICKET CREATION
    # ==============================================

    def _create(
        self,
        request: TicketRequest,
        started_at: float
    ) -> TicketResult:

        # ------------------------------------------
        # 1. Classify the issue
        # ------------------------------------------

        classification = self._classifier.classify(
            request.issue
        )

        # ------------------------------------------
        # 2. Prepare tool arguments
        # ------------------------------------------

        tool_arguments = {
            "employee_id": request.employee_id,
            "issue": request.issue,
            "category": classification.category.value,
            "priority": classification.priority.value
        }

        # Phase 7.5 - Idempotency

        if self._enable_idempotency:

            tool_arguments["request_id"] = (
                request.request_id
            )

        # ------------------------------------------
        # 3. Execute ticket creation tool
        # ------------------------------------------

        raw_result = self._creation_tool(
            **tool_arguments
        )

        if not isinstance(raw_result, dict):

            raise ValueError(
                "Invalid ticket creation tool response."
            )

        message = (
            raw_result.get("message")
            or "Ticket creation failed."
        )

        error_code = raw_result.get(
            "error_code"
        )

        idempotency_replayed = (
            raw_result.get("idempotency_replayed")
            is True
        )

        # ------------------------------------------
        # 4. Idempotency conflict
        # ------------------------------------------

        if error_code == "IDEMPOTENCY_CONFLICT":

            return self._result(
                request,
                started_at,
                TicketResultStatus.INVALID_REQUEST,
                message,
                classification=classification,
                created=False,
                error_code="IDEMPOTENCY_CONFLICT",
                idempotency_replayed=False
            )

        # ------------------------------------------
        # 5. Similarity duplicate
        # Phase 7.6 C
        # ------------------------------------------

        if (
            raw_result.get("match_type") == "similarity"
            or error_code
            == "DUPLICATE_CONFIRMATION_REQUIRED"
            or raw_result.get("confirmation_required")
            is True
        ):

            return self._handle_similarity_duplicate(
                request=request,
                started_at=started_at,
                classification=classification,
                raw_result=raw_result,
                idempotency_replayed=idempotency_replayed
            )

        # ------------------------------------------
        # 6. Handle unsuccessful tool response
        # ------------------------------------------

        if raw_result.get("success") is not True:

            if (
                message
                == "Employee ID was not found. "
                   "Ticket was not created."
            ):

                return self._result(
                    request,
                    started_at,
                    TicketResultStatus.NOT_FOUND,
                    message,
                    classification=classification,
                    created=False,
                    error_code="EMPLOYEE_NOT_FOUND",
                    idempotency_replayed=idempotency_replayed
                )

            return self._result(
                request,
                started_at,
                TicketResultStatus.FAILED,
                message,
                classification=classification,
                created=False,
                error_code="TICKET_CREATION_FAILED",
                idempotency_replayed=idempotency_replayed
            )

        # ------------------------------------------
        # 7. Validate ticket details
        # ------------------------------------------

        ticket = raw_result.get("ticket")

        if not isinstance(ticket, dict):

            raise ValueError(
                "Ticket creation response is missing "
                "ticket details."
            )

        ticket_id = ticket.get("ticket_id")

        if (
            not isinstance(ticket_id, str)
            or not ticket_id.strip()
        ):

            raise ValueError(
                "Ticket creation response is missing "
                "a valid ticket ID."
            )

        # ------------------------------------------
        # 8. Exact duplicate
        # ------------------------------------------

        if raw_result.get("created") is False:

            return self._result(
                request,
                started_at,
                TicketResultStatus.DUPLICATE,
                "A matching unresolved ticket "
                "already exists.",
                ticket_id=ticket_id,
                existing_ticket_id=ticket_id,
                data={
                    "ticket": ticket
                },
                classification=classification,
                created=False,
                duplicate_detected=True,
                approval_required=False,
                match_type="exact",
                similarity_score=1.0,
                idempotency_replayed=idempotency_replayed
            )

        # ------------------------------------------
        # 9. Validate creation status
        # ------------------------------------------

        if raw_result.get("created") is not True:

            raise ValueError(
                "Invalid ticket creation status."
            )

        # ------------------------------------------
        # 10. Successful ticket creation
        # ------------------------------------------

        return self._result(
            request,
            started_at,
            TicketResultStatus.SUCCESS,
            "Support ticket created successfully.",
            ticket_id=ticket_id,
            data={
                "ticket": ticket
            },
            classification=classification,
            created=True,
            duplicate_detected=False,
            approval_required=False,
            match_type="none",
            idempotency_replayed=idempotency_replayed
        )

    # ==============================================
    # SIMILARITY DUPLICATE APPROVAL
    # PHASE 7.6 C
    # ==============================================

    def _handle_similarity_duplicate(
        self,
        *,
        request,
        started_at,
        classification,
        raw_result,
        idempotency_replayed=False
    ) -> TicketResult:

        # ------------------------------------------
        # 1. Validate duplicate detection metadata
        # ------------------------------------------

        ticket = raw_result.get("ticket")

        if not isinstance(ticket, dict):

            ticket = {}

        existing_ticket_id = ticket.get(
            "ticket_id"
        )

        similarity_score = raw_result.get(
            "similarity_score"
        )

        valid_score = (
            type(similarity_score) in (int, float)
            and 0 < similarity_score <= 1
        )

        valid_context = (
            raw_result.get("created") is False
            and raw_result.get("success") is False
            and raw_result.get("duplicate_detected")
            is True
            and raw_result.get("match_type")
            == "similarity"
            and raw_result.get("confirmation_required")
            is True
            and isinstance(existing_ticket_id, str)
            and bool(existing_ticket_id.strip())
            and valid_score
        )

        if not valid_context:

            return self._result(
                request,
                started_at,
                TicketResultStatus.FAILED,
                "Duplicate detection returned "
                "inconsistent information. "
                "Ticket creation has been blocked.",
                classification=classification,
                created=False,
                error_code="INVALID_DUPLICATE_CONTEXT",
                idempotency_replayed=idempotency_replayed
            )

        # ------------------------------------------
        # 2. Validate session context
        # ------------------------------------------

        if not request.session_id:

            return self._result(
                request,
                started_at,
                TicketResultStatus.INVALID_REQUEST,
                "A valid session is required before "
                "requesting duplicate ticket approval.",
                classification=classification,
                created=False,
                duplicate_detected=True,
                approval_required=False,
                error_code="APPROVAL_SESSION_REQUIRED",
                idempotency_replayed=idempotency_replayed
            )

        # ------------------------------------------
        # 3. Require idempotency for approval
        # ------------------------------------------

        if not self._enable_idempotency:

            return self._result(
                request,
                started_at,
                TicketResultStatus.INVALID_REQUEST,
                "Idempotency must be enabled "
                "for approval registration.",
                classification=classification,
                created=False,
                duplicate_detected=True,
                error_code="APPROVAL_IDEMPOTENCY_REQUIRED"
            )

        # ------------------------------------------
        # 4. Register persistent approval
        # ------------------------------------------

        try:

            approval = (
                self._approval_service
                .register_duplicate_approval(
                    request_id=request.request_id,
                    session_id=request.session_id,
                    employee_id=request.employee_id,
                    issue=request.issue,
                    category=classification.category.value,
                    priority=classification.priority.value,
                    duplicate_detected=True,
                    match_type="similarity",
                    existing_ticket_id=existing_ticket_id,
                    similarity_score=similarity_score
                )
            )

        except (
            ApprovalConflictError,
            ApprovalOwnershipError
        ):

            return self._result(
                request,
                started_at,
                TicketResultStatus.INVALID_REQUEST,
                "The approval request conflicts "
                "with an existing request.",
                classification=classification,
                created=False,
                duplicate_detected=True,
                error_code="APPROVAL_CONFLICT",
                idempotency_replayed=idempotency_replayed
            )

        except (
            ApprovalContextError,
            ValidationError
        ):

            return self._result(
                request,
                started_at,
                TicketResultStatus.INVALID_REQUEST,
                "The approval request contains "
                "invalid information.",
                classification=classification,
                created=False,
                duplicate_detected=True,
                error_code="INVALID_APPROVAL_CONTEXT",
                idempotency_replayed=idempotency_replayed
            )

        except Exception as exc:

            logger.error(
                "Approval registration failed. "
                "request_id=%s error_type=%s",
                request.request_id,
                type(exc).__name__
            )

            return self._result(
                request,
                started_at,
                TicketResultStatus.FAILED,
                "Unable to register the approval. "
                "Retry using the same request ID.",
                classification=classification,
                created=False,
                duplicate_detected=True,
                error_code="APPROVAL_REGISTRATION_FAILED",
                idempotency_replayed=idempotency_replayed
            )

        # ------------------------------------------
        # 5. Build approval metadata
        # ------------------------------------------

        approval_metadata = {
            "classification": classification,
            "created": False,
            "duplicate_detected": True,
            "approval_id": approval.approval_id,
            "approval_status": approval.status,
            "approval_expires_at": approval.expires_at,
            "existing_ticket_id": approval.existing_ticket_id,
            "match_type": "similarity",
            "similarity_score": approval.similarity_score,
            "idempotency_replayed": idempotency_replayed,
            "data": {
                "ticket": ticket,
                "approval": approval.model_dump(
                    mode="json"
                )
            }
        }

        # ------------------------------------------
        # 6. Pending approval
        # ------------------------------------------

        if approval.status == ApprovalStatus.PENDING:

            return self._result(
                request,
                started_at,
                TicketResultStatus.APPROVAL_REQUIRED,
                "A potentially matching unresolved "
                "ticket exists. Human approval is "
                "required before creating another ticket.",
                approval_required=True,
                **approval_metadata
            )

        # ------------------------------------------
        # 7. Terminal approval replay
        # ------------------------------------------

        return self._result(
            request,
            started_at,
            TicketResultStatus.DUPLICATE,
            f"Existing approval status: "
            f"{approval.status.value}. "
            "No new ticket was created.",
            approval_required=False,
            error_code="APPROVAL_ALREADY_DECIDED",
            **approval_metadata
        )

    # ==============================================
    # TICKET LOOKUP
    # ==============================================

    def _lookup(
        self,
        request: TicketRequest,
        started_at: float
    ) -> TicketResult:

        # ------------------------------------------
        # 1. Execute appropriate lookup tool
        # ------------------------------------------

        if request.ticket_id:

            raw_result = self._lookup_tool(
                request.ticket_id
            )

        else:

            raw_result = self._employee_lookup_tool(
                request.employee_id
            )

        # ------------------------------------------
        # 2. Validate tool response
        # ------------------------------------------

        if not isinstance(raw_result, dict):

            raise ValueError(
                "Invalid ticket lookup tool response."
            )

        # ------------------------------------------
        # 3. Handle lookup failure
        # ------------------------------------------

        if raw_result.get("success") is not True:

            message = (
                raw_result.get("message")
                or "Ticket lookup failed."
            )

            if message.startswith(
                "No ticket found with ID "
            ):

                return self._result(
                    request,
                    started_at,
                    TicketResultStatus.NOT_FOUND,
                    message,
                    error_code="TICKET_NOT_FOUND"
                )

            if message == "Employee ID was not found.":

                return self._result(
                    request,
                    started_at,
                    TicketResultStatus.NOT_FOUND,
                    message,
                    error_code="EMPLOYEE_NOT_FOUND"
                )

            return self._result(
                request,
                started_at,
                TicketResultStatus.FAILED,
                message,
                error_code="TICKET_LOOKUP_FAILED"
            )

        # ------------------------------------------
        # 4. Individual ticket lookup
        # ------------------------------------------

        if request.ticket_id:

            ticket = raw_result.get("ticket")

            if not isinstance(ticket, dict):

                raise ValueError(
                    "Ticket lookup response is missing "
                    "ticket details."
                )

            ticket_id = ticket.get("ticket_id")

            if ticket_id != request.ticket_id:

                raise ValueError(
                    "Returned ticket ID does not match "
                    "the requested ticket ID."
                )

            return self._result(
                request,
                started_at,
                TicketResultStatus.SUCCESS,
                "Ticket details retrieved successfully.",
                ticket_id=ticket_id,
                data={
                    "ticket": ticket
                }
            )

        # ------------------------------------------
        # 5. Employee ticket lookup
        # ------------------------------------------

        tickets = raw_result.get("tickets")

        if not isinstance(tickets, list):

            raise ValueError(
                "Employee ticket lookup response "
                "is missing a valid ticket list."
            )

        return self._result(
            request,
            started_at,
            TicketResultStatus.SUCCESS,
            "Employee tickets retrieved successfully.",
            data={
                "tickets": tickets,
                "total_tickets": len(tickets)
            }
        )