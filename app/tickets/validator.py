import re

from dataclasses import dataclass

from app.tickets.contracts import (
    TicketRequest,
    TicketOperation
)


@dataclass(frozen=True)
class ValidationResult:

    valid: bool
    message: str = ""
    error_code: str | None = None


class TicketValidator:

    EMPLOYEE_ID_PATTERN = re.compile(
        r"^EMP[0-9]+$"
    )

    TICKET_ID_PATTERN = re.compile(
        r"^TKT[A-Z0-9]+$"
    )

    def validate(
        self,
        request: TicketRequest
    ) -> ValidationResult:

        if request.operation == TicketOperation.CREATE:

            if not request.employee_id:

                return ValidationResult(
                    False,
                    "Employee ID is required.",
                    "EMPLOYEE_ID_REQUIRED"
                )

            if not request.issue or not request.issue.strip():

                return ValidationResult(
                    False,
                    "Please describe your IT issue.",
                    "ISSUE_REQUIRED"
                )

        elif request.operation == TicketOperation.LOOKUP:

            if not request.ticket_id and not request.employee_id:

                return ValidationResult(
                    False,
                    "Please provide an employee ID or ticket ID.",
                    "LOOKUP_IDENTIFIER_REQUIRED"
                )

            if request.ticket_id and request.employee_id:

                return ValidationResult(
                    False,
                    "Please provide only one lookup identifier.",
                    "AMBIGUOUS_LOOKUP"
                )

        if request.employee_id:

            if not self.EMPLOYEE_ID_PATTERN.fullmatch(
                request.employee_id
            ):

                return ValidationResult(
                    False,
                    "Invalid employee ID format.",
                    "INVALID_EMPLOYEE_ID"
                )

        if request.ticket_id:

            if not self.TICKET_ID_PATTERN.fullmatch(
                request.ticket_id
            ):

                return ValidationResult(
                    False,
                    "Invalid ticket ID format.",
                    "INVALID_TICKET_ID"
                )

        return ValidationResult(
            valid=True
        )
import re

from dataclasses import dataclass

from app.tickets.contracts import (
    TicketRequest,
    TicketOperation
)


@dataclass(frozen=True)
class ValidationResult:

    valid: bool
    message: str = ""
    error_code: str | None = None


class TicketValidator:

    EMPLOYEE_ID_PATTERN = re.compile(
        r"^EMP[0-9]+$"
    )

    TICKET_ID_PATTERN = re.compile(
        r"^TKT[A-Z0-9]+$"
    )

    def validate(
        self,
        request: TicketRequest
    ) -> ValidationResult:

        if request.operation == TicketOperation.CREATE:

            if not request.employee_id:

                return ValidationResult(
                    False,
                    "Employee ID is required.",
                    "EMPLOYEE_ID_REQUIRED"
                )

            if not request.issue or not request.issue.strip():

                return ValidationResult(
                    False,
                    "Please describe your IT issue.",
                    "ISSUE_REQUIRED"
                )

        elif request.operation == TicketOperation.LOOKUP:

            if not request.ticket_id and not request.employee_id:

                return ValidationResult(
                    False,
                    "Please provide an employee ID or ticket ID.",
                    "LOOKUP_IDENTIFIER_REQUIRED"
                )

            if request.ticket_id and request.employee_id:

                return ValidationResult(
                    False,
                    "Please provide only one lookup identifier.",
                    "AMBIGUOUS_LOOKUP"
                )

        if request.employee_id:

            if not self.EMPLOYEE_ID_PATTERN.fullmatch(
                request.employee_id
            ):

                return ValidationResult(
                    False,
                    "Invalid employee ID format.",
                    "INVALID_EMPLOYEE_ID"
                )

        if request.ticket_id:

            if not self.TICKET_ID_PATTERN.fullmatch(
                request.ticket_id
            ):

                return ValidationResult(
                    False,
                    "Invalid ticket ID format.",
                    "INVALID_TICKET_ID"
                )

        return ValidationResult(
            valid=True
        )
import re

from dataclasses import dataclass

from app.tickets.contracts import (
    TicketRequest,
    TicketOperation
)


@dataclass(frozen=True)
class ValidationResult:

    valid: bool
    message: str = ""
    error_code: str | None = None


class TicketValidator:

    EMPLOYEE_ID_PATTERN = re.compile(
        r"^EMP[0-9]+$"
    )

    TICKET_ID_PATTERN = re.compile(
        r"^TKT[A-Z0-9]+$"
    )

    def validate(
        self,
        request: TicketRequest
    ) -> ValidationResult:

        if request.operation == TicketOperation.CREATE:

            if not request.employee_id:

                return ValidationResult(
                    False,
                    "Employee ID is required.",
                    "EMPLOYEE_ID_REQUIRED"
                )

            if not request.issue or not request.issue.strip():

                return ValidationResult(
                    False,
                    "Please describe your IT issue.",
                    "ISSUE_REQUIRED"
                )

        elif request.operation == TicketOperation.LOOKUP:

            if not request.ticket_id and not request.employee_id:

                return ValidationResult(
                    False,
                    "Please provide an employee ID or ticket ID.",
                    "LOOKUP_IDENTIFIER_REQUIRED"
                )

            if request.ticket_id and request.employee_id:

                return ValidationResult(
                    False,
                    "Please provide only one lookup identifier.",
                    "AMBIGUOUS_LOOKUP"
                )

        if request.employee_id:

            if not self.EMPLOYEE_ID_PATTERN.fullmatch(
                request.employee_id
            ):

                return ValidationResult(
                    False,
                    "Invalid employee ID format.",
                    "INVALID_EMPLOYEE_ID"
                )

        if request.ticket_id:

            if not self.TICKET_ID_PATTERN.fullmatch(
                request.ticket_id
            ):

                return ValidationResult(
                    False,
                    "Invalid ticket ID format.",
                    "INVALID_TICKET_ID"
                )

        return ValidationResult(
            valid=True
        )