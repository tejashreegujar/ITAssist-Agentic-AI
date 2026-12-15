from app.tickets.idempotency import (
    IdempotencyService
)

from app.database.idempotency_repository import (
    IdempotencyRepository
)
from datetime import datetime, timezone
from uuid import uuid4

from app.database.db import get_connection

from app.tickets.duplicate_detector import (
    DuplicateDetector
)


OPEN_STATUSES = (
    "Open",
    "In Progress",
    "Pending",
    "Reopened"
)

VALID_PRIORITIES = frozenset({
    "Low",
    "Medium",
    "High",
    "Critical"
})


def normalize_issue(issue: str) -> str:

    return " ".join(
        issue.lower().strip().split()
    )


def _get_unresolved_tickets(
    connection,
    employee_id: str
):

    placeholders = ", ".join(
        "?" for _ in OPEN_STATUSES
    )

    statuses = tuple(
        status.casefold()
        for status in OPEN_STATUSES
    )

    cursor = connection.execute(
        f"""
        SELECT *
        FROM tickets
        WHERE employee_id = ?
          AND LOWER(TRIM(status)) IN ({placeholders})
        ORDER BY created_at DESC, ticket_id ASC
        """,
        (employee_id, *statuses)
    )

    return [
        dict(row)
        for row in cursor.fetchall()
    ]


def _find_exact_duplicate(
    connection,
    employee_id: str,
    issue: str
):

    placeholders = ", ".join(
        "?" for _ in OPEN_STATUSES
    )

    statuses = tuple(
        status.casefold()
        for status in OPEN_STATUSES
    )

    cursor = connection.execute(
        f"""
        SELECT *
        FROM tickets
        WHERE employee_id = ?
          AND issue_normalized = ?
          AND LOWER(TRIM(status)) IN ({placeholders})
        ORDER BY created_at DESC, ticket_id ASC
        LIMIT 1
        """,
        (
            employee_id,
            normalize_issue(issue),
            *statuses
        )
    )

    row = cursor.fetchone()

    return dict(row) if row else None


def find_duplicate_ticket(
    employee_id: str,
    issue: str
):
    """
    Preserve the existing exact duplicate lookup API.
    """

    employee_id = employee_id.strip().upper()

    with get_connection() as connection:

        return _find_exact_duplicate(
            connection,
            employee_id,
            issue
        )


def detect_duplicate_ticket(
    employee_id: str,
    issue: str
):
    """
    Read-only duplicate detection for diagnostics.

    Do not use this function as authorization
    to insert a ticket outside a transaction.
    """

    employee_id = employee_id.strip().upper()

    with get_connection() as connection:

        tickets = _get_unresolved_tickets(
            connection,
            employee_id
        )

        detector = DuplicateDetector()

        return detector.detect(
            employee_id=employee_id,
            issue=issue,
            existing_tickets=tickets
        )


def insert_ticket(connection, employee_id, issue, category, priority):
    """Insert within caller-owned transaction after business validation."""
    now = datetime.now(
            timezone.utc
        ).isoformat(timespec="seconds")

    ticket_id = (
            f"TKT{uuid4().hex[:8].upper()}"
        )

        # 5. Insert within the same transaction.

    connection.execute(
            """
            INSERT INTO tickets (
                ticket_id,
                employee_id,
                issue,
                issue_normalized,
                category,
                priority,
                status,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticket_id,
                employee_id,
                issue,
                normalize_issue(issue),
                category,
                priority,
                "Open",
                now,
                now
            )
        )

    return ticket_id, now


def _create_ticket_core(
    connection,
    employee_id: str,
    issue: str,
    category: str = "General",
    priority: str = "Medium"
):
    """
    Atomically detect duplicates and create a ticket.

    Similarity candidates are returned for confirmation.
    No new ticket is inserted for a duplicate candidate.
    """

    if (
        not isinstance(employee_id, str)
        or not employee_id.strip()
    ):

        raise ValueError(
            "Employee ID is required."
        )

    if (
        not isinstance(issue, str)
        or not issue.strip()
    ):

        raise ValueError(
            "Issue description is required."
        )

    if not isinstance(priority, str):

        raise ValueError(
            "Invalid priority."
        )

    priority = priority.strip().capitalize()

    if priority not in VALID_PRIORITIES:

        raise ValueError(
            "Invalid priority."
        )

    employee_id = employee_id.strip().upper()

    issue = issue.strip()

    category = (
        category.strip()
        if isinstance(category, str)
        and category.strip()
        else "General"
    )

        # 1. Preserve existing exact-match behavior.

    exact_duplicate = _find_exact_duplicate(
            connection,
            employee_id,
            issue
        )

    if exact_duplicate:

            return {
                "created": False,
                "duplicate": exact_duplicate,
                "duplicate_detected": True,
                "match_type": "exact",
                "similarity_score": 1.0,
                "confirmation_required": False,
                "reason": "EXACT_MATCH"
            }

        # 2. Retrieve unresolved tickets using
        #    the same transaction.

    existing_tickets = _get_unresolved_tickets(
            connection,
            employee_id
        )

        # 3. Perform intelligent duplicate detection.

    detector = DuplicateDetector()

    duplicate_result = detector.detect(
            employee_id=employee_id,
            issue=issue,
            existing_tickets=existing_tickets
        )

    if duplicate_result.duplicate_detected:

            return {
                "created": False,
                "duplicate": duplicate_result.ticket,
                "duplicate_detected": True,
                "match_type": duplicate_result.match_type,
                "similarity_score": (
                    duplicate_result.similarity_score
                ),
                "confirmation_required": (
                    duplicate_result.match_type == "similarity"
                ),
                "reason": duplicate_result.reason,
                "candidates_checked": (
                    duplicate_result.candidates_checked
                )
            }

        # 4. Generate ticket information.

    ticket_id, now = insert_ticket(connection, employee_id, issue, category, priority)

    return {
            "created": True,
            "duplicate_detected": False,
            "match_type": "none",
            "confirmation_required": False,
            "similarity_score": 0.0,
            "candidates_checked": (
                duplicate_result.candidates_checked
            ),
            "ticket": {
                "ticket_id": ticket_id,
                "employee_id": employee_id,
                "issue": issue,
                "category": category,
                "priority": priority,
                "status": "Open",
                "created_at": now
            }
        }

def create_ticket(
    employee_id: str,
    issue: str,
    category: str = "General",
    priority: str = "Medium",
    request_id: str | None = None
):
    """
    Execute ticket creation atomically.

    If request_id is supplied, persist and replay
    the original repository operation result.
    """

    # Backward-compatible execution for legacy callers.

    if request_id is None:

        with get_connection(
            immediate=True
        ) as connection:

            return _create_ticket_core(
                connection=connection,
                employee_id=employee_id,
                issue=issue,
                category=category,
                priority=priority
            )

    # Build the request fingerprint before opening
    # the write transaction.

    normalized_category = (
        category.strip()
        if isinstance(category, str)
        and category.strip()
        else "General"
    )

    request = IdempotencyService.build_creation_request(
        request_id=request_id,
        employee_id=employee_id,
        issue=issue,
        category=normalized_category,
        priority=priority
    )

    repository = IdempotencyRepository()

    with get_connection(
        immediate=True
    ) as connection:

        # Step 1: Check for a previous operation.

        existing_result = repository.find(
            connection,
            request
        )

        if existing_result is not None:

            return {
                **existing_result,
                "request_id": request.request_id,
                "idempotency_replayed": True
            }

        # Step 2: Execute existing business logic.

        result = _create_ticket_core(
            connection=connection,
            employee_id=employee_id,
            issue=issue,
            category=normalized_category,
            priority=priority
        )

        # Step 3: Save the original operation result.

        repository.save(
            connection=connection,
            request=request,
            result=result
        )

        # Step 4: Both records commit when the
        # connection context exits successfully.

        return {
            **result,
            "request_id": request.request_id,
            "idempotency_replayed": False
        }

def get_ticket(ticket_id: str):
    from app.security.identity import principal, has_execution_identity
    if not has_execution_identity():
        return None
    owner = principal.get()
    scope = " AND employee_id = ?" if owner is not None else ""
    params = (ticket_id.strip().upper(),)
    if owner is not None:
        params += (owner.employee_id,)

    with get_connection() as connection:

        cursor = connection.execute(
            """
            SELECT *
            FROM tickets
            WHERE ticket_id = ?
            """ + scope,
            params
        )

        result = cursor.fetchone()

    return dict(result) if result else None


def get_employee_tickets(employee_id: str):
    from app.security.identity import allowed
    if not allowed(employee_id):
        return []

    with get_connection() as connection:

        cursor = connection.execute(
            """
            SELECT *
            FROM tickets
            WHERE employee_id = ?
            ORDER BY created_at DESC
            """,
            (employee_id.strip().upper(),)
        )

        return [
            dict(row)
            for row in cursor.fetchall()
        ]