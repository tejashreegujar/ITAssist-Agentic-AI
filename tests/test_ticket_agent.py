import pytest

from unittest.mock import Mock

from app.agents.ticket_agent import TicketAgent

from app.tickets.service import TicketService

from app.tickets.classifier import TicketClassifier

from app.tickets.contracts import (
    TicketOperation,
    TicketResultStatus
)


@pytest.fixture
def ticket():

    return {
        "ticket_id": "TKT12345678",
        "employee_id": "EMP1024",
        "issue": "VPN connection failure",
        "category": "VPN",
        "priority": "High",
        "status": "Open"
    }


@pytest.mark.parametrize(
    "issue, category, priority",
    [
        ("VPN connection failure", "VPN", "High"),
        ("Outlook email is not working", "Email", "Medium"),
        ("Laptop keyboard is broken", "Hardware", "Medium"),
        ("WiFi network is unavailable", "Network", "Medium"),
        ("Production down due to ransomware", "Security", "Critical"),
        ("How to install software", "Software", "Low"),
        ("General question", "General", "Low")
    ]
)
def test_classification(
    issue,
    category,
    priority
):

    result = TicketClassifier().classify(issue)

    assert result.category.value == category

    assert result.priority.value == priority


def test_ticket_creation(ticket):

    tool = Mock(
        return_value={
            "success": True,
            "created": True,
            "ticket": ticket
        }
    )

    agent = TicketAgent(
        service=TicketService(
            creation_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ001",
        operation=TicketOperation.CREATE,
        employee_id="emp1024",
        issue="VPN connection failure"
    )

    assert result.status == TicketResultStatus.SUCCESS

    assert result.created is True

    assert result.ticket_id == "TKT12345678"

    tool.assert_called_once_with(
        employee_id="EMP1024",
        issue="VPN connection failure",
        category="VPN",
        priority="High"
    )


def test_duplicate_ticket(ticket):

    tool = Mock(
        return_value={
            "success": True,
            "created": False,
            "ticket": ticket
        }
    )

    agent = TicketAgent(
        service=TicketService(
            creation_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ002",
        operation=TicketOperation.CREATE,
        employee_id="EMP1024",
        issue="VPN connection failure"
    )

    assert result.status == TicketResultStatus.DUPLICATE

    assert result.created is False

    assert result.duplicate_detected is True


@pytest.mark.parametrize(
    "employee_id, issue, error_code",
    [
        (None, "VPN issue", "EMPLOYEE_ID_REQUIRED"),
        ("EMP1024", None, "ISSUE_REQUIRED"),
        ("INVALID", "VPN issue", "INVALID_EMPLOYEE_ID")
    ]
)
def test_invalid_creation(
    employee_id,
    issue,
    error_code
):

    tool = Mock()

    agent = TicketAgent(
        service=TicketService(
            creation_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ003",
        operation=TicketOperation.CREATE,
        employee_id=employee_id,
        issue=issue
    )

    assert result.error_code == error_code

    tool.assert_not_called()


def test_employee_not_found():

    tool = Mock(
        return_value={
            "success": False,
            "message": (
                "Employee ID was not found. "
                "Ticket was not created."
            )
        }
    )

    agent = TicketAgent(
        service=TicketService(
            creation_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ004",
        operation=TicketOperation.CREATE,
        employee_id="EMP9999",
        issue="VPN failure"
    )

    assert result.error_code == "EMPLOYEE_NOT_FOUND"

    assert result.created is False


def test_ticket_lookup(ticket):

    tool = Mock(
        return_value={
            "success": True,
            "ticket": ticket
        }
    )

    agent = TicketAgent(
        service=TicketService(
            lookup_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ005",
        operation=TicketOperation.LOOKUP,
        ticket_id="tkt12345678"
    )

    assert result.status == TicketResultStatus.SUCCESS

    assert result.ticket_id == "TKT12345678"

    tool.assert_called_once_with("TKT12345678")


def test_employee_ticket_lookup(ticket):

    tool = Mock(
        return_value={
            "success": True,
            "tickets": [ticket],
            "total_tickets": 1
        }
    )

    agent = TicketAgent(
        service=TicketService(
            employee_lookup_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ006",
        operation=TicketOperation.LOOKUP,
        employee_id="EMP1024"
    )

    assert result.status == TicketResultStatus.SUCCESS

    assert result.data["total_tickets"] == 1


def test_ticket_not_found():

    tool = Mock(
        return_value={
            "success": False,
            "message": "No ticket found with ID TKT9999."
        }
    )

    agent = TicketAgent(
        service=TicketService(
            lookup_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ007",
        operation=TicketOperation.LOOKUP,
        ticket_id="TKT9999"
    )

    assert result.error_code == "TICKET_NOT_FOUND"


def test_database_exception():

    tool = Mock(
        side_effect=RuntimeError(
            "Simulated database failure"
        )
    )

    agent = TicketAgent(
        service=TicketService(
            creation_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ008",
        operation=TicketOperation.CREATE,
        employee_id="EMP1024",
        issue="VPN issue"
    )

    assert result.status == TicketResultStatus.FAILED

    assert result.error_code == "TICKET_OPERATION_FAILED"


def test_missing_ticket_identifier():

    tool = Mock()

    agent = TicketAgent(
        service=TicketService(
            lookup_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ009",
        operation=TicketOperation.LOOKUP
    )

    assert result.error_code == "LOOKUP_IDENTIFIER_REQUIRED"

    tool.assert_not_called()


def test_invalid_tool_response():

    tool = Mock(
        return_value={
            "success": True,
            "created": True
        }
    )

    agent = TicketAgent(
        service=TicketService(
            creation_tool=tool
        )
    )

    result = agent.execute(
        request_id="REQ010",
        operation=TicketOperation.CREATE,
        employee_id="EMP1024",
        issue="VPN issue"
    )

    assert result.status == TicketResultStatus.FAILED

    assert result.created is False