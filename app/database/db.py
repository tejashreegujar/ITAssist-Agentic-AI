import sqlite3

from pathlib import Path
from contextlib import contextmanager

from app.database.approval_schema import (
    initialize_approval_schema
)


# ==============================================
# DATABASE CONFIGURATION
# ==============================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATABASE_PATH = PROJECT_ROOT / "data" / "tickets.db"

DATABASE_TIMEOUT_SECONDS = 10


# ==============================================
# DATABASE CONNECTION MANAGER
# ==============================================

@contextmanager
def get_connection(immediate: bool = False):
    """
    Provide a managed SQLite database connection.

    immediate=True acquires the write transaction
    before executing duplicate checks or other
    transactional database operations.
    """

    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = sqlite3.connect(
        str(DATABASE_PATH),
        timeout=DATABASE_TIMEOUT_SECONDS
    )

    connection.row_factory = sqlite3.Row

    try:

        # Enable foreign key enforcement.

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        # Acquire write transaction when required.

        if immediate:

            connection.execute(
                "BEGIN IMMEDIATE"
            )

        yield connection

        # Commit successful operations.

        connection.commit()

    except BaseException:

        # Roll back failed operations.

        connection.rollback()

        raise

    finally:

        # Always release database connection.

        connection.close()


# ==============================================
# DATABASE INITIALIZATION
# ==============================================

def initialize_database():
    """
    Initialize all ITAssist database tables
    and indexes.

    Supports:

    - Ticket persistence
    - Duplicate detection
    - Persistent idempotency
    - Human-in-the-Loop approval persistence
    - Approval audit history

    Safe to execute multiple times.
    """

    with get_connection(immediate=True) as connection:

        # ======================================
        # 1. TICKETS TABLE
        # ======================================

        connection.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT UNIQUE NOT NULL,
                employee_id TEXT NOT NULL,
                issue TEXT NOT NULL,
                issue_normalized TEXT NOT NULL,
                category TEXT,
                priority TEXT NOT NULL DEFAULT 'Medium',
                status TEXT NOT NULL DEFAULT 'Open',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        # ======================================
        # 2. TICKET INDEXES
        # ======================================

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
                idx_ticket_employee
            ON tickets(employee_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
                idx_ticket_status
            ON tickets(status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
                idx_ticket_employee_status
            ON tickets(employee_id, status)
        """)

        # ======================================
        # 3. IDEMPOTENCY REQUESTS TABLE
        # Phase 7.5
        # ======================================

        connection.execute("""
            CREATE TABLE IF NOT EXISTS
                idempotency_requests (
                    request_id TEXT PRIMARY KEY NOT NULL,
                    operation TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
        """)

        # ======================================
        # 4. IDEMPOTENCY INDEX
        # ======================================

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
                idx_idempotency_created_at
            ON idempotency_requests(created_at)
        """)

        # ======================================
        # 5. APPROVAL DATABASE SCHEMA
        # Phase 7.6 B
        # ======================================

        initialize_approval_schema(connection)
        connection.execute("CREATE TABLE IF NOT EXISTS approval_executions (approval_id TEXT PRIMARY KEY REFERENCES approval_requests(approval_id), result_json TEXT NOT NULL)")

        # All database operations must finish
        # before exiting this connection block.

    # Connection committed and closed.

    return str(DATABASE_PATH)