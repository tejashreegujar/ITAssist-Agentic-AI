from datetime import datetime, timezone
from typing import Any

import sqlite3

from app.database.db import (
    get_connection
)

from app.approvals.contracts import (
    ApprovalCommand,
    ApprovalRequest,
    ApprovalStatus
)

from app.approvals.lifecycle import (
    ApprovalLifecycleService
)


# ==============================================
# REPOSITORY EXCEPTIONS
# ==============================================

class ApprovalRepositoryError(RuntimeError):

    pass


class ApprovalNotFoundError(ApprovalRepositoryError):

    pass


class ApprovalConflictError(ApprovalRepositoryError):

    pass


class ApprovalOwnershipError(ApprovalRepositoryError):

    pass


# ==============================================
# APPROVAL REPOSITORY
# ==============================================

class ApprovalRepository:

    VERSION = "1.0.0"

    # Fields defining the original approval payload.
    # Generated identifiers and timestamps are excluded
    # so that a legitimate retry returns the original
    # persisted approval.

    PAYLOAD_FIELDS = (
        "request_id",
        "session_id",
        "employee_id",
        "issue",
        "category",
        "priority",
        "approval_type",
        "existing_ticket_id",
        "similarity_score",
        "policy_version"
    )

    def __init__(
        self,
        lifecycle: ApprovalLifecycleService | None = None
    ):

        self._lifecycle = (
            lifecycle
            if lifecycle is not None
            else ApprovalLifecycleService()
        )

    # ==========================================
    # UTC TIMESTAMP
    # ==========================================

    @staticmethod
    def _utc_now(
        now: datetime | None = None
    ) -> datetime:

        value = (
            now
            if now is not None
            else datetime.now(timezone.utc)
        )

        if (
            not isinstance(value, datetime)
            or value.tzinfo is None
            or value.utcoffset() is None
        ):

            raise ValueError(
                "Timezone-aware datetime required."
            )

        return value.astimezone(timezone.utc)

    @classmethod
    def _serialize_time(
        cls,
        value: datetime
    ) -> str:

        return cls._utc_now(value).isoformat(
            timespec="microseconds"
        )

    # ==========================================
    # IDENTIFIER VALIDATION
    # ==========================================

    @staticmethod
    def _validate_identifier(
        value: str,
        field_name: str
    ) -> str:

        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value.strip()) > 100
        ):

            raise ValueError(
                f"Invalid {field_name}."
            )

        return value.strip()

    # ==========================================
    # ROW MAPPING
    # ==========================================

    @staticmethod
    def _from_row(
        row: sqlite3.Row | None
    ) -> ApprovalRequest | None:

        if row is None:

            return None

        return ApprovalRequest.model_validate(
            dict(row)
        )

    # ==========================================
    # SERIALIZE APPROVAL
    # ==========================================

    @classmethod
    def _to_record(
        cls,
        approval: ApprovalRequest
    ) -> dict[str, Any]:

        record = approval.model_dump(
            mode="json"
        )

        record["created_at"] = cls._serialize_time(
            approval.created_at
        )

        record["expires_at"] = cls._serialize_time(
            approval.expires_at
        )

        record["decided_at"] = (
            cls._serialize_time(
                approval.decided_at
            )
            if approval.decided_at is not None
            else None
        )

        return record

    # ==========================================
    # PRIVATE LOOKUP BY APPROVAL ID
    # ==========================================

    def _find_by_id(
        self,
        connection: sqlite3.Connection,
        approval_id: str
    ) -> ApprovalRequest | None:

        row = connection.execute(
            """
            SELECT *
            FROM approval_requests
            WHERE approval_id = ?
            """,
            (approval_id,)
        ).fetchone()

        return self._from_row(row)

    # ==========================================
    # PRIVATE LOOKUP BY REQUEST ID
    # ==========================================

    def _find_by_request_id(
        self,
        connection: sqlite3.Connection,
        request_id: str
    ) -> ApprovalRequest | None:

        row = connection.execute(
            """
            SELECT *
            FROM approval_requests
            WHERE request_id = ?
            """,
            (request_id,)
        ).fetchone()

        return self._from_row(row)

    # ==========================================
    # COMPARE APPROVAL PAYLOADS
    # ==========================================

    def _same_payload(
        self,
        existing: ApprovalRequest,
        incoming: ApprovalRequest
    ) -> bool:

        return all(
            getattr(existing, field)
            == getattr(incoming, field)

            for field in self.PAYLOAD_FIELDS
        )

    # ==========================================
    # SESSION OWNERSHIP CHECK
    # ==========================================

    @staticmethod
    def _validate_session(
        approval: ApprovalRequest,
        session_id: str
    ) -> None:

        if approval.session_id != session_id:

            raise ApprovalOwnershipError(
                "Approval does not belong "
                "to the current session."
            )

    # ==========================================
    # INSERT AUDIT EVENT
    # ==========================================

    def _insert_audit_event(
        self,
        connection: sqlite3.Connection,
        approval: ApprovalRequest,
        event_type: str,
        previous_status: str | None,
        actor_id: str,
        reason: str | None,
        event_at: datetime
    ) -> None:

        connection.execute(
            """
            INSERT INTO approval_audit_log
            (
                approval_id,
                event_type,
                previous_status,
                new_status,
                actor_id,
                reason,
                event_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                approval.approval_id,
                event_type,
                previous_status,
                approval.status.value,
                actor_id,
                reason,
                self._serialize_time(event_at)
            )
        )

    # ==========================================
    # CREATE APPROVAL
    # ==========================================

    def create(
        self,
        approval: ApprovalRequest
    ) -> ApprovalRequest:

        if not isinstance(
            approval,
            ApprovalRequest
        ):

            raise TypeError(
                "ApprovalRequest is required."
            )

        # Revalidate the complete model.

        approval = ApprovalRequest.model_validate(
            approval.model_dump()
        )

        if approval.status != ApprovalStatus.PENDING:

            raise ApprovalConflictError(
                "Only pending approvals can be registered."
            )

        with get_connection(
            immediate=True
        ) as connection:

            # Persistent idempotency for registration.

            existing = self._find_by_request_id(
                connection,
                approval.request_id
            )

            if existing is not None:

                if not self._same_payload(
                    existing,
                    approval
                ):

                    raise ApprovalConflictError(
                        "Request ID already belongs "
                        "to a different approval payload."
                    )

                return existing

            # Protect against approval ID collision.

            existing_id = self._find_by_id(
                connection,
                approval.approval_id
            )

            if existing_id is not None:

                raise ApprovalConflictError(
                    "Approval ID already exists."
                )

            record = self._to_record(
                approval
            )

            connection.execute(
                """
                INSERT INTO approval_requests
                (
                    approval_id,
                    request_id,
                    session_id,
                    employee_id,
                    issue,
                    category,
                    priority,
                    approval_type,
                    status,
                    existing_ticket_id,
                    similarity_score,
                    created_at,
                    expires_at,
                    decided_at,
                    decided_by,
                    decision_reason,
                    policy_version
                )
                VALUES
                (
                    :approval_id,
                    :request_id,
                    :session_id,
                    :employee_id,
                    :issue,
                    :category,
                    :priority,
                    :approval_type,
                    :status,
                    :existing_ticket_id,
                    :similarity_score,
                    :created_at,
                    :expires_at,
                    :decided_at,
                    :decided_by,
                    :decision_reason,
                    :policy_version
                )
                """,
                record
            )

            self._insert_audit_event(
                connection=connection,
                approval=approval,
                event_type="created",
                previous_status=None,
                actor_id="SYSTEM",
                reason="Approval request registered.",
                event_at=approval.created_at
            )

            return approval

    # ==========================================
    # GET APPROVAL BY ID
    # ==========================================

    def get_by_id(
        self,
        approval_id: str,
        session_id: str
    ) -> ApprovalRequest | None:

        approval_id = self._validate_identifier(
            approval_id,
            "approval_id"
        )

        session_id = self._validate_identifier(
            session_id,
            "session_id"
        )

        with get_connection() as connection:

            approval = self._find_by_id(
                connection,
                approval_id
            )

            if approval is not None:

                self._validate_session(
                    approval,
                    session_id
                )

            return approval

        # ==========================================
    # GET APPROVAL BY AUTHENTICATED EMPLOYEE
    # Historical read-only access
    # ==========================================

    def get_by_id_for_employee(
        self,
        approval_id: str,
        employee_id: str
    ) -> ApprovalRequest | None:

        approval_id = self._validate_identifier(
            approval_id,
            "approval_id"
        )

        employee_id = self._validate_identifier(
            employee_id,
            "employee_id"
        )

        with get_connection() as connection:

            approval = self._find_by_id(
                connection,
                approval_id
            )

            if approval is None:
                return None

            if approval.employee_id != employee_id:
                return None

            return approval
    # ==========================================
    # GET APPROVAL BY ORIGINAL REQUEST ID
    # ==========================================

    def get_by_request_id(
        self,
        request_id: str,
        session_id: str
    ) -> ApprovalRequest | None:

        request_id = self._validate_identifier(
            request_id,
            "request_id"
        )

        session_id = self._validate_identifier(
            session_id,
            "session_id"
        )

        with get_connection() as connection:

            approval = self._find_by_request_id(
                connection,
                request_id
            )

            if approval is not None:

                self._validate_session(
                    approval,
                    session_id
                )

            return approval

    # ==========================================
    # LIST ACTIVE PENDING APPROVALS
    # ==========================================

    def list_pending(
        self,
        session_id: str,
        now: datetime | None = None
    ) -> list[ApprovalRequest]:

        session_id = self._validate_identifier(
            session_id,
            "session_id"
        )

        current_time = self._serialize_time(
            self._utc_now(now)
        )

        with get_connection() as connection:

            rows = connection.execute(
                """
                SELECT *
                FROM approval_requests
                WHERE session_id = ?
                  AND status = 'pending'
                  AND expires_at > ?
                ORDER BY
                    created_at ASC,
                    approval_id ASC
                """,
                (
                    session_id,
                    current_time
                )
            ).fetchall()

            return [
                self._from_row(row)
                for row in rows
            ]

    # ==========================================
    # PERSIST STATUS TRANSITION
    # ==========================================

    def _persist_transition(
        self,
        connection: sqlite3.Connection,
        previous: ApprovalRequest,
        updated: ApprovalRequest
    ) -> ApprovalRequest:

        if previous == updated:

            return previous

        if (
            previous.approval_id
            != updated.approval_id
            or not self._same_payload(
                previous,
                updated
            )
            or previous.created_at
                != updated.created_at
            or previous.expires_at
                != updated.expires_at
        ):

            raise ApprovalConflictError(
                "Approval payload cannot be modified."
            )

        if (
            previous.status != ApprovalStatus.PENDING
            or updated.status == ApprovalStatus.PENDING
        ):

            raise ApprovalConflictError(
                "Invalid approval status transition."
            )

        record = self._to_record(
            updated
        )

        cursor = connection.execute(
            """
            UPDATE approval_requests
            SET
                status = :status,
                decided_at = :decided_at,
                decided_by = :decided_by,
                decision_reason = :decision_reason
            WHERE approval_id = :approval_id
              AND status = 'pending'
            """,
            record
        )

        if cursor.rowcount != 1:

            raise ApprovalConflictError(
                "Approval status has already changed."
            )

        self._insert_audit_event(
            connection=connection,
            approval=updated,
            event_type=updated.status.value,
            previous_status=previous.status.value,
            actor_id=updated.decided_by,
            reason=updated.decision_reason,
            event_at=updated.decided_at
        )

        return updated

    # ==========================================
    # APPLY APPROVAL DECISION
    # ==========================================

    def apply_decision(
        self,
        command: ApprovalCommand,
        session_id: str,
        now: datetime | None = None
    ) -> ApprovalRequest:

        if not isinstance(
            command,
            ApprovalCommand
        ):

            raise TypeError(
                "ApprovalCommand is required."
            )

        command = ApprovalCommand.model_validate(
            command.model_dump()
        )

        session_id = self._validate_identifier(
            session_id,
            "session_id"
        )

        with get_connection(
            immediate=True
        ) as connection:

            # Obtain current time after acquiring
            # the transaction lock.

            current_time = self._utc_now(now)

            approval = self._find_by_id(
                connection,
                command.approval_id
            )

            if approval is None:

                raise ApprovalNotFoundError(
                    "Approval request was not found."
                )

            self._validate_session(
                approval,
                session_id
            )

            # Existing deterministic lifecycle rules.

            updated = self._lifecycle.apply_decision(
                approval=approval,
                command=command,
                now=current_time
            )

            # Status and audit event share one
            # database transaction.

            return self._persist_transition(
                connection=connection,
                previous=approval,
                updated=updated
            )

    # ==========================================
    # EXPIRE PENDING APPROVALS
    # ==========================================

    def expire_pending(
        self,
        session_id: str | None = None,
        now: datetime | None = None
    ) -> int:

        if session_id is not None:

            session_id = self._validate_identifier(
                session_id,
                "session_id"
            )

        expired_count = 0

        with get_connection(
            immediate=True
        ) as connection:

            current_time = self._utc_now(now)

            sql = """
                SELECT *
                FROM approval_requests
                WHERE status = 'pending'
                  AND expires_at <= ?
            """

            parameters = [
                self._serialize_time(
                    current_time
                )
            ]

            if session_id is not None:

                sql += " AND session_id = ?"

                parameters.append(
                    session_id
                )

            sql += """
                ORDER BY
                    expires_at ASC,
                    approval_id ASC
            """

            rows = connection.execute(
                sql,
                parameters
            ).fetchall()

            for row in rows:

                approval = self._from_row(row)

                updated = (
                    self._lifecycle.expire_if_required(
                        approval=approval,
                        now=current_time
                    )
                )

                if (
                    updated.status
                    == ApprovalStatus.EXPIRED
                ):

                    self._persist_transition(
                        connection=connection,
                        previous=approval,
                        updated=updated
                    )

                    expired_count += 1

        return expired_count

    # ==========================================
    # GET APPROVAL AUDIT HISTORY
    # ==========================================

    def get_audit_history(
        self,
        approval_id: str,
        session_id: str
    ) -> list[dict[str, Any]]:

        approval_id = self._validate_identifier(
            approval_id,
            "approval_id"
        )

        session_id = self._validate_identifier(
            session_id,
            "session_id"
        )

        with get_connection() as connection:

            approval = self._find_by_id(
                connection,
                approval_id
            )

            if approval is None:

                raise ApprovalNotFoundError(
                    "Approval request was not found."
                )

            self._validate_session(
                approval,
                session_id
            )

            rows = connection.execute(
                """
                SELECT
                    event_id,
                    approval_id,
                    event_type,
                    previous_status,
                    new_status,
                    actor_id,
                    reason,
                    event_at
                FROM approval_audit_log
                WHERE approval_id = ?
                ORDER BY event_id ASC
                """,
                (approval_id,)
            ).fetchall()

            return [
                dict(row)
                for row in rows
            ]