import hashlib
import json
import re

from dataclasses import dataclass


class IdempotencyConflictError(ValueError):
    """Request ID was reused with a different payload."""


@dataclass(frozen=True)
class IdempotencyRequest:

    request_id: str
    operation: str
    fingerprint: str


class IdempotencyService:

    VERSION = "1.0.0"

    REQUEST_ID_PATTERN = re.compile(
        r"^[A-Za-z0-9_-]{1,100}$"
    )

    @classmethod
    def validate_request_id(cls, request_id: str) -> str:

        if not isinstance(request_id, str):

            raise ValueError("Invalid request ID.")

        request_id = request_id.strip()

        if not cls.REQUEST_ID_PATTERN.fullmatch(request_id):

            raise ValueError("Invalid request ID format.")

        return request_id

    @staticmethod
    def normalize_text(value: str) -> str:

        if not isinstance(value, str):

            raise ValueError("Invalid request payload.")

        return value.strip()

    @classmethod
    def build_creation_request(
        cls,
        request_id: str,
        employee_id: str,
        issue: str,
        category: str,
        priority: str
    ) -> IdempotencyRequest:

        request_id = cls.validate_request_id(request_id)

        payload = {
            "version": cls.VERSION,
            "operation": "ticket_creation",
            "employee_id": (
                cls.normalize_text(employee_id).upper()
            ),
            "issue": cls.normalize_text(issue),
            "category": cls.normalize_text(category),
            "priority": (
                cls.normalize_text(priority).capitalize()
            )
        }

        serialized = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False
        )

        fingerprint = hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()

        return IdempotencyRequest(
            request_id=request_id,
            operation="ticket_creation",
            fingerprint=fingerprint
        )