
from app.database.db import initialize_database
from app.database.employee_repository import get_employee
from app.database.ticket_repository import create_ticket


def initialize():
    database = initialize_database()

    # Validate that the sample employee exists.
    employee = get_employee("EMP1024")

    if employee:
        result = create_ticket(
            employee_id="EMP1024",
            issue="VPN connection failure",
            category="VPN",
            priority="High"
        )

        if result["created"]:
            print("Sample ticket created:", result["ticket"]["ticket_id"])
        else:
            print(
                "Sample ticket already exists:",
                result["duplicate"]["ticket_id"]
            )

    print("Database initialized successfully.")
    print("Database location:", database)


if __name__ == "__main__":
    initialize()
