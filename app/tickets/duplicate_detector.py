from dataclasses import dataclass
from typing import Any

from app.tickets.similarity import (
    TicketSimilarityEngine
)


@dataclass(frozen=True)
class DuplicateDetectionResult:

    duplicate_detected: bool
    ticket: dict[str, Any] | None = None
    similarity_score: float = 0.0
    match_type: str = "none"
    reason: str = "NO_DUPLICATE_FOUND"
    candidates_checked: int = 0


class DuplicateDetector:

    VERSION = "1.0.0"

    UNRESOLVED_STATUSES = frozenset({
        "open",
        "in progress",
        "pending",
        "reopened"
    })

    def __init__(
        self,
        similarity_engine: TicketSimilarityEngine | None = None
    ):

        self.similarity_engine = (
            similarity_engine
            or TicketSimilarityEngine()
        )

    def detect(
        self,
        employee_id: str,
        issue: str,
        existing_tickets: list[dict[str, Any]]
    ) -> DuplicateDetectionResult:

        if not isinstance(employee_id, str):
            raise ValueError("Invalid employee ID.")

        employee_id = employee_id.strip().upper()

        if not employee_id:
            raise ValueError("Employee ID is required.")

        if not isinstance(issue, str) or not issue.strip():
            raise ValueError("Issue is required.")

        if not isinstance(existing_tickets, list):
            raise ValueError("Invalid ticket collection.")

        candidates_checked = 0
        matches = []

        for ticket in existing_tickets:

            if not isinstance(ticket, dict):
                raise ValueError("Invalid ticket record.")

            ticket_employee = str(
                ticket.get("employee_id") or ""
            ).strip().upper()

            if ticket_employee != employee_id:
                continue

            status = str(
                ticket.get("status") or ""
            ).strip().casefold()

            if status not in self.UNRESOLVED_STATUSES:
                continue

            existing_issue = ticket.get("issue")
            ticket_id = ticket.get("ticket_id")

            if (
                not isinstance(existing_issue, str)
                or not existing_issue.strip()
                or not isinstance(ticket_id, str)
                or not ticket_id.strip()
            ):
                raise ValueError(
                    "Invalid unresolved ticket record."
                )

            candidates_checked += 1

            similarity = self.similarity_engine.compare(
                issue,
                existing_issue
            )

            if similarity.duplicate_candidate:

                matches.append(
                    (ticket, similarity)
                )

        if not matches:

            return DuplicateDetectionResult(
                duplicate_detected=False,
                candidates_checked=candidates_checked
            )

        # Prefer exact matches, then the highest score.
        # Ticket ID provides deterministic tie-breaking.
        matches.sort(
            key=lambda item: (
                -int(item[1].exact_match),
                -item[1].score,
                item[0]["ticket_id"]
            )
        )

        best_ticket, best_similarity = matches[0]

        return DuplicateDetectionResult(
            duplicate_detected=True,
            ticket=dict(best_ticket),
            similarity_score=best_similarity.score,
            match_type=(
                "exact"
                if best_similarity.exact_match
                else "similarity"
            ),
            reason=best_similarity.reason,
            candidates_checked=candidates_checked
        )