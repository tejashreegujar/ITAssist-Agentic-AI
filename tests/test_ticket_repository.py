import pytest

from app.database import db

from app.database.ticket_repository import (
    create_ticket,
    get_ticket,
    get_employee_tickets,
    find_duplicate_ticket,
    detect_duplicate_ticket
)


@pytest.fixture
def test_database(tmp_path, monkeypatch):

    database_path = tmp_path / "test_tickets.db"

    monkeypatch.setattr(
        db,
        "DATABASE_PATH",
        database_path
    )

    db.initialize_database()

    return database_path


def test_create_unique_ticket(test_database):

    result = create_ticket(
        employee_id="EMP1024",
        issue="VPN connection failure",
        category="VPN",
        priority="High"
    )

    assert result["created"] is True

    assert result["duplicate_detected"] is False

    ticket = get_ticket(
        result["ticket"]["ticket_id"]
    )

    assert ticket is not None

    assert ticket["category"] == "VPN"

    assert ticket["priority"] == "High"


def test_exact_duplicate(test_database):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    second = create_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    assert first["created"] is True

    assert second["created"] is False

    assert second["match_type"] == "exact"

    assert second["confirmation_required"] is False

    assert (
        second["duplicate"]["ticket_id"]
        == first["ticket"]["ticket_id"]
    )

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


def test_similarity_duplicate(test_database):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    second = create_ticket(
        "EMP1024",
        "Unable to connect to VPN"
    )

    assert second["created"] is False

    assert second["match_type"] == "similarity"

    assert second["confirmation_required"] is True

    assert second["similarity_score"] == 1.0

    assert (
        second["duplicate"]["ticket_id"]
        == first["ticket"]["ticket_id"]
    )

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


def test_different_issue(test_database):

    create_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    result = create_ticket(
        "EMP1024",
        "VPN password reset"
    )

    assert result["created"] is True

    assert len(
        get_employee_tickets("EMP1024")
    ) == 2


def test_employee_isolation(test_database):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    second = create_ticket(
        "EMP9999",
        "VPN connection failure"
    )

    assert first["created"] is True

    assert second["created"] is True

    assert (
        first["ticket"]["ticket_id"]
        != second["ticket"]["ticket_id"]
    )


def test_resolved_ticket_allows_new_ticket(
    test_database
):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure"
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
        "VPN connection failure"
    )

    assert second["created"] is True


def test_critical_priority(test_database):

    result = create_ticket(
        employee_id="EMP1024",
        issue="Production down due to ransomware",
        category="Security",
        priority="Critical"
    )

    assert result["created"] is True

    ticket = get_ticket(
        result["ticket"]["ticket_id"]
    )

    assert ticket["priority"] == "Critical"


@pytest.mark.parametrize(
    "priority",
    ["Low", "Medium", "High", "Critical"]
)
def test_valid_priorities(
    test_database,
    priority
):

    result = create_ticket(
        "EMP1024",
        "Printer malfunction",
        priority=priority
    )

    assert result["created"] is True

    assert (
        result["ticket"]["priority"]
        == priority
    )


def test_invalid_priority(test_database):

    with pytest.raises(ValueError):

        create_ticket(
            "EMP1024",
            "VPN connection failure",
            priority="Unknown"
        )

    assert get_employee_tickets(
        "EMP1024"
    ) == []


def test_employee_normalization(test_database):

    result = create_ticket(
        " emp1024 ",
        "VPN connection failure"
    )

    assert (
        result["ticket"]["employee_id"]
        == "EMP1024"
    )


def test_existing_exact_lookup(test_database):

    first = create_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    result = find_duplicate_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    assert (
        result["ticket_id"]
        == first["ticket"]["ticket_id"]
    )


def test_read_only_similarity_detection(
    test_database
):

    create_ticket(
        "EMP1024",
        "VPN connection failure"
    )

    result = detect_duplicate_ticket(
        "EMP1024",
        "Cannot connect to VPN"
    )

    assert result.duplicate_detected is True

    assert result.match_type == "similarity"

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


def test_transaction_rollback(test_database):

    with pytest.raises(RuntimeError):

        with db.get_connection(
            immediate=True
        ) as connection:

            connection.execute("""
                INSERT INTO tickets (
                    ticket_id,
                    employee_id,
                    issue,
                    issue_normalized,
                    category,
                    priority,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                "TKTROLLBACK",
                "EMP1024",
                "Test issue",
                "test issue",
                "General",
                "Medium",
                "Open",
                "2026-01-01T00:00:00+00:00",
                "2026-01-01T00:00:00+00:00"
            ))

            raise RuntimeError(
                "Simulated transaction failure"
            )

    assert get_ticket(
        "TKTROLLBACK"
    ) is None