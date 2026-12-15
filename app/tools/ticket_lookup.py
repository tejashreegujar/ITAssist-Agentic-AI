from app.security.identity import allowed, has_execution_identity

from app.database.employee_repository import get_employee
from app.database.ticket_repository import get_ticket, get_employee_tickets


def lookup_ticket(ticket_id: str):
    """Retrieve a ticket using its ticket ID."""

    if not ticket_id or not ticket_id.strip():
        return {
            "success": False,
            "message": "Please provide a ticket ID."
        }

    if not has_execution_identity():
        return {"success": False, "message": "Ticket was not found."}

    ticket = get_ticket(ticket_id.strip().upper())

    if not ticket or not allowed(ticket.get("employee_id")):
        return {
            "success": False,
            "message": f"No ticket found with ID {ticket_id}."
        }

    return {
        "success": True,
        "ticket": ticket
    }


def lookup_employee_tickets(employee_id: str):
    """Retrieve tickets belonging to a validated employee."""

    if not employee_id or not employee_id.strip():
        return {
            "success": False,
            "message": "Please provide an employee ID."
        }

    if not allowed(employee_id):
        return {"success":False,"message":"Employee ID was not found."}
    employee = get_employee(employee_id)

    if not employee:
        return {
            "success": False,
            "message": "Employee ID was not found."
        }

    tickets = get_employee_tickets(employee_id)

    return {
        "success": True,
        "employee": employee,
        "tickets": tickets,
        "total_tickets": len(tickets)
    }
