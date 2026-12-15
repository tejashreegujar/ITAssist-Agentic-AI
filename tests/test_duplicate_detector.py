import pytest

from app.tickets.duplicate_detector import (
    DuplicateDetector
)


@pytest.fixture
def detector():
    return DuplicateDetector()


def make_ticket(
    ticket_id="TKT00000001",
    employee_id="EMP1024",
    issue="VPN connection failure",
    status="Open"
):

    return {
        "ticket_id": ticket_id,
        "employee_id": employee_id,
        "issue": issue,
        "category": "VPN",
        "priority": "High",
        "status": status
    }


def test_exact_duplicate(detector):

    result = detector.detect(
        "EMP1024",
        "VPN connection failure",
        [make_ticket()]
    )

    assert result.duplicate_detected is True
    assert result.match_type == "exact"
    assert result.similarity_score == 1.0
    assert result.ticket["ticket_id"] == "TKT00000001"


def test_similarity_duplicate(detector):

    result = detector.detect(
        "EMP1024",
        "Unable to connect to VPN",
        [make_ticket()]
    )

    assert result.duplicate_detected is True
    assert result.match_type == "similarity"
    assert result.similarity_score == 1.0


def test_different_employee(detector):

    result = detector.detect(
        "EMP9999",
        "VPN connection failure",
        [make_ticket()]
    )

    assert result.duplicate_detected is False
    assert result.candidates_checked == 0


@pytest.mark.parametrize(
    "status",
    ["Closed", "Resolved", "Cancelled"]
)
def test_resolved_tickets_ignored(
    detector,
    status
):

    result = detector.detect(
        "EMP1024",
        "VPN connection failure",
        [make_ticket(status=status)]
    )

    assert result.duplicate_detected is False


@pytest.mark.parametrize(
    "status",
    ["Open", "In Progress", "Pending", "Reopened"]
)
def test_unresolved_tickets(
    detector,
    status
):

    result = detector.detect(
        "EMP1024",
        "VPN connection failure",
        [make_ticket(status=status)]
    )

    assert result.duplicate_detected is True


def test_different_issue(detector):

    result = detector.detect(
        "EMP1024",
        "VPN password reset",
        [make_ticket()]
    )

    assert result.duplicate_detected is False
    assert result.candidates_checked == 1


def test_empty_ticket_collection(detector):

    result = detector.detect(
        "EMP1024",
        "VPN connection failure",
        []
    )

    assert result.duplicate_detected is False
    assert result.candidates_checked == 0
    assert result.ticket is None


def test_exact_match_preferred(detector):

    tickets = [
        make_ticket(
            ticket_id="TKT00000001",
            issue="Unable to connect to VPN"
        ),
        make_ticket(
            ticket_id="TKT00000002",
            issue="VPN connection failure"
        )
    ]

    result = detector.detect(
        "EMP1024",
        "VPN connection failure",
        tickets
    )

    assert result.ticket["ticket_id"] == "TKT00000002"
    assert result.match_type == "exact"
    assert result.candidates_checked == 2


def test_deterministic_tie_breaking(detector):

    tickets = [
        make_ticket(ticket_id="TKT00000002"),
        make_ticket(ticket_id="TKT00000001")
    ]

    result = detector.detect(
        "EMP1024",
        "VPN connection failure",
        tickets
    )

    assert result.ticket["ticket_id"] == "TKT00000001"


def test_employee_id_normalization(detector):

    result = detector.detect(
        " emp1024 ",
        "VPN connection failure",
        [make_ticket()]
    )

    assert result.duplicate_detected is True


def test_candidate_count(detector):

    tickets = [
        make_ticket(),
        make_ticket(employee_id="EMP9999"),
        make_ticket(status="Closed"),
        make_ticket(
            ticket_id="TKT00000002",
            issue="VPN password reset"
        )
    ]

    result = detector.detect(
        "EMP1024",
        "VPN connection failure",
        tickets
    )

    assert result.candidates_checked == 2


@pytest.mark.parametrize(
    "employee_id, issue",
    [
        ("", "VPN failure"),
        ("EMP1024", ""),
        ("EMP1024", "   "),
        (None, "VPN failure")
    ]
)
def test_invalid_request(
    detector,
    employee_id,
    issue
):

    with pytest.raises(ValueError):

        detector.detect(
            employee_id,
            issue,
            []
        )


def test_invalid_ticket_collection(detector):

    with pytest.raises(ValueError):

        detector.detect(
            "EMP1024",
            "VPN failure",
            None
        )


def test_malformed_ticket(detector):

    ticket = make_ticket()
    del ticket["issue"]

    with pytest.raises(ValueError):

        detector.detect(
            "EMP1024",
            "VPN failure",
            [ticket]
        )


def test_original_ticket_not_modified(detector):

    ticket = make_ticket()

    original = dict(ticket)

    result = detector.detect(
        "EMP1024",
        "VPN connection failure",
        [ticket]
    )

    assert ticket == original
    assert result.ticket is not ticket