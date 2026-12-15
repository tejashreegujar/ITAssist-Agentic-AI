import sqlite3


def initialize_approval_schema(
    connection: sqlite3.Connection
) -> None:

    # ==========================================
    # APPROVAL REQUESTS
    # ==========================================

    connection.execute("""
        CREATE TABLE IF NOT EXISTS approval_requests
        (
            approval_id TEXT PRIMARY KEY NOT NULL,

            request_id TEXT NOT NULL UNIQUE,

            session_id TEXT NOT NULL,

            employee_id TEXT NOT NULL,

            issue TEXT NOT NULL,

            category TEXT NOT NULL,

            priority TEXT NOT NULL
                CHECK (
                    priority IN (
                        'Low',
                        'Medium',
                        'High',
                        'Critical'
                    )
                ),

            approval_type TEXT NOT NULL
                CHECK (
                    approval_type IN (
                        'similarity_duplicate'
                    )
                ),

            status TEXT NOT NULL
                CHECK (
                    status IN (
                        'pending',
                        'approved',
                        'rejected',
                        'expired',
                        'cancelled'
                    )
                ),

            existing_ticket_id TEXT NOT NULL,

            similarity_score REAL NOT NULL
                CHECK (
                    similarity_score >= 0
                    AND similarity_score <= 1
                ),

            created_at TEXT NOT NULL,

            expires_at TEXT NOT NULL,

            decided_at TEXT,

            decided_by TEXT,

            decision_reason TEXT,

            policy_version TEXT NOT NULL,

            CHECK (expires_at > created_at),

            CHECK (
                (
                    status = 'pending'
                    AND decided_at IS NULL
                    AND decided_by IS NULL
                    AND decision_reason IS NULL
                )
                OR
                (
                    status <> 'pending'
                    AND decided_at IS NOT NULL
                    AND decided_by IS NOT NULL
                )
            )
        )
    """)

    # ==========================================
    # APPROVAL AUDIT LOG
    # ==========================================

    connection.execute("""
        CREATE TABLE IF NOT EXISTS approval_audit_log
        (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,

            approval_id TEXT NOT NULL,

            event_type TEXT NOT NULL
                CHECK (
                    event_type IN (
                        'created',
                        'approved',
                        'rejected',
                        'expired',
                        'cancelled'
                    )
                ),

            previous_status TEXT,

            new_status TEXT NOT NULL
                CHECK (
                    new_status IN (
                        'pending',
                        'approved',
                        'rejected',
                        'expired',
                        'cancelled'
                    )
                ),

            actor_id TEXT NOT NULL,

            reason TEXT,

            event_at TEXT NOT NULL,

            FOREIGN KEY (approval_id)
                REFERENCES approval_requests(approval_id)
                ON DELETE RESTRICT
        )
    """)

    # ==========================================
    # DATABASE INDEXES
    # ==========================================

    connection.execute("""
        CREATE INDEX IF NOT EXISTS
            idx_approval_session_status
        ON approval_requests (
            session_id,
            status,
            created_at
        )
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS
            idx_approval_employee_status
        ON approval_requests (
            employee_id,
            status
        )
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS
            idx_approval_status_expiration
        ON approval_requests (
            status,
            expires_at
        )
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS
            idx_approval_audit_approval
        ON approval_audit_log (
            approval_id,
            event_id
        )
    """)