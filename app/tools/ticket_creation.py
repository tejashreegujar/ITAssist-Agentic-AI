from app.security.identity import allowed
import logging

from app.tickets.idempotency import (
    IdempotencyConflictError
)

from app.database.employee_repository import (
    get_employee
)

from app.database.ticket_repository import (
    create_ticket
)


logger = logging.getLogger(__name__)


def create_support_ticket(
    employee_id: str,
    issue: str,
    category: str = "General",
    priority: str = "Medium",
    request_id: str | None = None
):

    # ==========================================
    # 1. Validate employee ID
    # ==========================================

    if (
        not isinstance(employee_id, str)
        or not employee_id.strip()
    ):

        return {
            "success": False,
            "message": "Employee ID is required."
        }

    # ==========================================
    # 2. Validate issue description
    # ==========================================

    if (
        not isinstance(issue, str)
        or not issue.strip()
    ):

        return {
            "success": False,
            "message": "Please describe your IT issue."
        }

    # Normalize employee ID.

    employee_id = employee_id.strip().upper()

    if not allowed(employee_id):
        return {"success":False,"message":"Employee ID was not found."}

    try:

        # ==========================================
        # 3. Validate employee existence
        # ==========================================

        employee = get_employee(employee_id)

        if not employee:

            return {
                "success": False,
                "message": (
                    "Employee ID was not found. "
                    "Ticket was not created."
                )
            }

        # ==========================================
        # 4. Execute atomic ticket creation
        # Phase 7.5: Persistent Idempotency
        # ==========================================

        result = create_ticket(
            employee_id=employee_id,
            issue=issue,
            category=category,
            priority=priority,
            request_id=request_id
        )

        # ==========================================
        # 5. Extract idempotency metadata
        # ==========================================

        idempotency_metadata = {
            "request_id": result.get("request_id"),

            "idempotency_replayed": result.get(
                "idempotency_replayed",
                False
            )
        }

        # ==========================================
        # 6. Handle duplicate ticket detection
        # ==========================================

        if not result["created"]:

            duplicate = result["duplicate"]

            confirmation_required = result.get(
                "confirmation_required",
                False
            )

            # ======================================
            # 6.1 Similarity-based duplicate
            # ======================================

            if confirmation_required:
                return {
                    "success": False,
                    "created": False,
                    "message": "A potentially matching unresolved ticket exists.",
                    "ticket": duplicate,
                    "duplicate_detected": True,
                    "match_type": "similarity",
                    "similarity_score": result["similarity_score"],
                    "confirmation_required": True,
                    "error_code": "DUPLICATE_CONFIRMATION_REQUIRED",
                    **idempotency_metadata
                }

            # ======================================
            # 6.2 Exact duplicate
            # ======================================

            return {
                "success": True,

                "created": False,

                "message": (
                    "A matching unresolved ticket "
                    "already exists."
                ),

                "ticket": duplicate,

                "duplicate_detected": True,

                "match_type": "exact",

                "similarity_score": 1.0,

                "confirmation_required": False,

                # Phase 7.5
                **idempotency_metadata
            }

        # ==========================================
        # 7. Successful ticket creation
        # ==========================================

        return {
            "success": True,

            "created": True,

            "message": (
                "Support ticket created successfully."
            ),

            "employee": employee,

            "ticket": result["ticket"],

            "duplicate_detected": False,

            "confirmation_required": False,

            "match_type": "none",

            # Phase 7.5
            **idempotency_metadata
        }

    # ==============================================
    # 8. Handle idempotency conflict
    # Phase 7.5
    # ==============================================

    except IdempotencyConflictError:

        logger.warning(
            "Ticket creation rejected. "
            "reason=IDEMPOTENCY_CONFLICT"
        )

        return {
            "success": False,

            "created": False,

            "message": (
                "This request ID was already used "
                "with a different request payload."
            ),

            "error_code": "IDEMPOTENCY_CONFLICT",

            "request_id": request_id,

            "idempotency_replayed": False
        }

    # ==============================================
    # 9. Handle validation errors
    # ==============================================

    except ValueError as exc:

        return {
            "success": False,

            "message": str(exc)
        }

    # ==============================================
    # 10. Handle unexpected database errors
    # ==============================================

    except Exception as exc:

        logger.error(
            "Ticket creation failed. error_type=%s",
            type(exc).__name__
        )

        return {
            "success": False,

            "message": (
                "Unable to create the ticket "
                "due to a database error."
            )
        }