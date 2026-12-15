"""Explicit local demo seeding; never overwrites existing tickets."""
import json
from datetime import datetime, timezone
from pathlib import Path
from app.database.db import initialize_database, get_connection
from app.database.employee_repository import get_employee
from app.database.ticket_repository import normalize_issue

def main():
    rows = json.loads((Path(__file__).resolve().parents[1] / "data/sample_tickets.json").read_text(encoding="utf-8"))
    initialize_database()
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(immediate=True) as conn:
        for row in rows:
            if not get_employee(row["employee_id"]):
                raise ValueError("Unknown sample employee")
            conn.execute("""INSERT INTO tickets (ticket_id, employee_id, issue, issue_normalized, category, priority, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(ticket_id) DO NOTHING""", (row["ticket_id"], row["employee_id"], row["issue"], normalize_issue(row["issue"]), row["category"], row["priority"], row["status"], now, now))
    print("Sample tickets initialized. Provision a demo identity separately.")

if __name__ == "__main__":
    main()
