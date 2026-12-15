import pytest

from app.database import db

from app.database.ticket_repository import (
    create_ticket,
    get_employee_tickets
)

from app.database.idempotency_repository import (
    IdempotencyRepository
)

from app.tickets.idempotency import (
    IdempotencyService,
    IdempotencyConflictError
)


# ==============================================
# DATABASE FIXTURE
# ==============================================

@pytest.fixture
def test_database(tmp_path, monkeypatch):

    database_path = tmp_path / "idempotency.db"

    monkeypatch.setattr(
        db,
        "DATABASE_PATH",
        database_path
    )

    db.initialize_database()

    return database_path


# ==============================================
# HELPER FUNCTIONS
# ==============================================

def create_request(
    request_id="REQ-001",
    employee_id="EMP1024",
    issue="VPN connection failure",
    category="VPN",
    priority="High"
):

    return IdempotencyService.build_creation_request(
        request_id=request_id,
        employee_id=employee_id,
        issue=issue,
        category=category,
        priority=priority
    )


def count_requests():

    with db.get_connection() as connection:

        return connection.execute(
            "SELECT COUNT(*) FROM idempotency_requests"
        ).fetchone()[0]


# ==============================================
# FINGERPRINT TESTS
# ==============================================

def test_fingerprint_deterministic():

    first = create_request()
    second = create_request()

    assert first.fingerprint == second.fingerprint

    assert len(first.fingerprint) == 64


def test_employee_normalization():

    first = create_request(
        employee_id="EMP1024"
    )

    second = create_request(
        employee_id=" emp1024 "
    )

    assert first.fingerprint == second.fingerprint


@pytest.mark.parametrize(
    "changes",
    [
        {"employee_id": "EMP9999"},
        {"issue": "Laptop keyboard broken"},
        {"category": "Hardware"},
        {"priority": "Critical"}
    ]
)
def test_payload_changes_fingerprint(changes):

    first = create_request()

    second = create_request(**changes)

    assert first.fingerprint != second.fingerprint


@pytest.mark.parametrize(
    "request_id",
    [
        "",
        "   ",
        None,
        "REQ 001",
        "x" * 101
    ]
)
def test_invalid_request_id(request_id):

    with pytest.raises(ValueError):

        create_request(request_id=request_id)


# ==============================================
# PERSISTENT IDEMPOTENCY TESTS
# ==============================================

def test_first_request_creates_ticket(test_database):

    result = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    assert result["created"] is True

    assert result["idempotency_replayed"] is False

    assert result["request_id"] == "REQ-001"

    assert count_requests() == 1


def test_same_request_replayed(test_database):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    second = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    assert second["idempotency_replayed"] is True

    assert second["created"] is True

    assert first["ticket"] == second["ticket"]

    assert count_requests() == 1

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


def test_conflicting_payload_rejected(test_database):

    create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    with pytest.raises(IdempotencyConflictError):

        create_ticket(
            "EMP1024",
            "Laptop keyboard broken",
            request_id="REQ-001"
        )

    assert count_requests() == 1

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


def test_different_employee_conflict(test_database):

    create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    with pytest.raises(IdempotencyConflictError):

        create_ticket(
            "EMP9999",
            "VPN connection failure",
            request_id="REQ-001"
        )

    assert get_employee_tickets("EMP9999") == []

    assert count_requests() == 1


def test_different_request_id(test_database):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    second = create_ticket(
        "EMP1024",
        "Laptop keyboard broken",
        request_id="REQ-002"
    )

    assert first["created"] is True

    assert second["created"] is True

    assert count_requests() == 2


# ==============================================
# DUPLICATE DETECTION INTEGRATION
# ==============================================

def test_exact_duplicate_result_replayed(
    test_database
):

    create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    duplicate = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-002"
    )

    replay = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-002"
    )

    assert duplicate["created"] is False

    assert replay["created"] is False

    assert replay["idempotency_replayed"] is True

    assert replay["duplicate"] == duplicate["duplicate"]

    assert count_requests() == 2


def test_similarity_result_replayed(test_database):

    create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    first = create_ticket(
        "EMP1024",
        "Unable to connect to VPN",
        request_id="REQ-002"
    )

    second = create_ticket(
        "EMP1024",
        "Unable to connect to VPN",
        request_id="REQ-002"
    )

    assert first["confirmation_required"] is True

    assert second["confirmation_required"] is True

    assert second["idempotency_replayed"] is True

    assert first["duplicate"] == second["duplicate"]

    assert count_requests() == 2


# ==============================================
# TICKET LIFECYCLE TESTS
# ==============================================

def test_replay_after_ticket_resolved(test_database):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    with db.get_connection() as connection:

        connection.execute(
            """
            UPDATE tickets
            SET status = 'Resolved'
            WHERE ticket_id = ?
            """,
            (first["ticket"]["ticket_id"],)
        )

    replay = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    assert replay["idempotency_replayed"] is True

    assert replay["ticket"] == first["ticket"]

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


def test_new_request_after_resolution(test_database):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    with db.get_connection() as connection:

        connection.execute(
            """
            UPDATE tickets
            SET status = 'Resolved'
            WHERE ticket_id = ?
            """,
            (first["ticket"]["ticket_id"],)
        )

    second = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-002"
    )

    assert second["created"] is True

    assert (
        second["ticket"]["ticket_id"]
        != first["ticket"]["ticket_id"]
    )

    assert count_requests() == 2


def test_persistence_across_connections(
    test_database
):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    db.initialize_database()

    second = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    assert second["idempotency_replayed"] is True

    assert second["ticket"] == first["ticket"]

    assert count_requests() == 1


# ==============================================
# TRANSACTION AND ROLLBACK TESTS
# ==============================================

def test_atomic_rollback(
    test_database,
    monkeypatch
):

    def failing_save(*args, **kwargs):

        raise RuntimeError(
            "Simulated idempotency storage failure"
        )

    monkeypatch.setattr(
        IdempotencyRepository,
        "save",
        staticmethod(failing_save)
    )

    with pytest.raises(RuntimeError):

        create_ticket(
            "EMP1024",
            "VPN connection failure",
            request_id="REQ-001"
        )

    assert count_requests() == 0

    assert get_employee_tickets("EMP1024") == []


def test_legacy_creation_without_request_id(
    test_database
):

    result = create_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    assert result["created"] is True

    assert count_requests() == 0


def test_invalid_priority_not_persisted(
    test_database
):

    with pytest.raises(ValueError):

        create_ticket(
            "EMP1024",
            "VPN connection failure",
            priority="Invalid",
            request_id="REQ-001"
        )

    assert count_requests() == 0

    assert get_employee_tickets("EMP1024") == []


def test_retry_after_rollback(
    test_database,
    monkeypatch
):

    original_save = IdempotencyRepository.save

    def failing_save(*args, **kwargs):

        raise RuntimeError("Simulated failure")

    monkeypatch.setattr(
        IdempotencyRepository,
        "save",
        staticmethod(failing_save)
    )

    with pytest.raises(RuntimeError):

        create_ticket(
            "EMP1024",
            "VPN connection failure",
            request_id="REQ-001"
        )

    monkeypatch.setattr(
        IdempotencyRepository,
        "save",
        staticmethod(original_save)
    )

    result = create_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    assert result["created"] is True

    assert result["idempotency_replayed"] is False

    assert count_requests() == 1

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


# ==============================================
# TICKET CREATION TOOL INTEGRATION
# ==============================================

def test_tool_replay(test_database, monkeypatch):

    from app.tools import ticket_creation

    monkeypatch.setattr(
        ticket_creation,
        "get_employee",
        lambda employee_id: {
            "employee_id": employee_id
        }
    )

    first = ticket_creation.create_support_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    second = ticket_creation.create_support_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    assert first["success"] is True

    assert second["success"] is True

    assert second["idempotency_replayed"] is True

    assert first["ticket"] == second["ticket"]


def test_tool_conflict(test_database, monkeypatch):

    from app.tools import ticket_creation

    monkeypatch.setattr(
        ticket_creation,
        "get_employee",
        lambda employee_id: {
            "employee_id": employee_id
        }
    )

    ticket_creation.create_support_ticket(
        "EMP1024",
        "VPN connection failure",
        request_id="REQ-001"
    )

    result = ticket_creation.create_support_ticket(
        "EMP1024",
        "Laptop keyboard broken",
        request_id="REQ-001"
    )

    assert result["success"] is False

    assert result["error_code"] == "IDEMPOTENCY_CONFLICT"

    assert count_requests() == 1


# ==============================================
# TICKET SERVICE INTEGRATION
# ==============================================

def test_ticket_service_replay(
    test_database,
    monkeypatch
):

    from app.tools import ticket_creation

    from app.tickets.service import TicketService

    from app.tickets.contracts import (
        TicketRequest,
        TicketOperation
    )

    monkeypatch.setattr(
        ticket_creation,
        "get_employee",
        lambda employee_id: {
            "employee_id": employee_id
        }
    )

    service = TicketService(
        creation_tool=ticket_creation.create_support_ticket,
        enable_idempotency=True
    )

    request = TicketRequest(
        request_id="REQ-001",
        operation=TicketOperation.CREATE,
        employee_id="EMP1024",
        issue="VPN connection failure"
    )

    first = service.execute(request)

    second = service.execute(request)

    assert first.created is True

    assert second.created is True

    assert second.idempotency_replayed is True

    assert first.ticket_id == second.ticket_id

    assert count_requests() == 1