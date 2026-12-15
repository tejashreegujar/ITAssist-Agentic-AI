import json

from datetime import datetime, timezone

from app.tickets.idempotency import (
    IdempotencyRequest,
    IdempotencyConflictError
)


class IdempotencyRepository:

    @staticmethod
    def find(connection, request: IdempotencyRequest):

        row = connection.execute(
            """
            SELECT
                request_id,
                operation,
                fingerprint,
                result_json
            FROM idempotency_requests
            WHERE request_id = ?
            """,
            (request.request_id,)
        ).fetchone()

        if row is None:

            return None

        if (
            row["operation"] != request.operation
            or row["fingerprint"] != request.fingerprint
        ):

            raise IdempotencyConflictError(
                "Request ID has already been used "
                "with a different payload."
            )

        result = json.loads(row["result_json"])

        if not isinstance(result, dict):

            raise RuntimeError(
                "Invalid stored idempotency result."
            )

        return result

    @staticmethod
    def save(
        connection,
        request: IdempotencyRequest,
        result: dict
    ):

        if not isinstance(result, dict):

            raise ValueError(
                "Invalid idempotency result."
            )

        serialized = json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False
        )

        created_at = datetime.now(
            timezone.utc
        ).isoformat()

        connection.execute(
            """
            INSERT INTO idempotency_requests (
                request_id,
                operation,
                fingerprint,
                result_json,
                created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                request.request_id,
                request.operation,
                request.fingerprint,
                serialized,
                created_at
            )
        )