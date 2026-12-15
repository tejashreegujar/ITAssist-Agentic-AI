import logging

from pydantic import ValidationError

from app.tickets.contracts import (
    TicketRequest,
    TicketResult,
    TicketOperation,
    TicketResultStatus
)

from app.tickets.service import TicketService


logger = logging.getLogger(__name__)


class TicketAgent:

    def __init__(
        self,
        service=None
    ):

        self._service = service or TicketService()

    def execute(
    self,
    request_id: str,
    operation: TicketOperation,
    employee_id: str | None = None,
    ticket_id: str | None = None,
    issue: str | None = None,
    session_id: str | None = None
) -> TicketResult:

        try:

            request = TicketRequest(
                request_id=request_id,
                operation=operation,
                employee_id=employee_id,
                ticket_id=ticket_id,
                issue=issue,
                session_id=session_id
            )

        except ValidationError:

            logger.warning(
                "Ticket request validation failed. "
                "request_id=%s",
                request_id
            )

            return TicketResult(
                request_id=request_id,
                operation=operation,
                status=TicketResultStatus.INVALID_REQUEST,
                message="Invalid ticket request.",
                error_code="INVALID_TICKET_REQUEST"
            )

        result = self._service.execute(
            request
        )

        logger.info(
            "Ticket specialist completed. "
            "request_id=%s operation=%s "
            "status=%s execution_time_ms=%.2f",
            request_id,
            operation.value,
            result.status.value,
            result.execution_time_ms
        )

        return result