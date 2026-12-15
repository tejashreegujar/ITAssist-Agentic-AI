
import pytest

from app.tickets.similarity import TicketSimilarityEngine
from app.tickets.duplicate_detector import DuplicateDetector


@pytest.fixture
def engine():
    return TicketSimilarityEngine()


@pytest.mark.parametrize(
    "variant",
    [
        "VPN connection is failing.",
        "VPN connection failing",
        "VPN connection has failed",
        "VPN connection keeps failing",
        "VPN connection is not working",
        "VPN connection not working",
        "VPN connection failed",
        "VPN not connecting",
        "Unable to connect to VPN",
    ],
)
def test_connection_paraphrases(engine, variant):

    result = engine.compare(
        "VPN connection failure",
        variant
    )

    assert result.duplicate_candidate is True
    assert result.exact_match is False
    assert result.score >= engine.threshold


@pytest.mark.parametrize(
    "different_issue",
    [
        "VPN password reset",
        "VPN password locked",
        "Laptop connection failure",
        "WiFi connection failure",
        "Email connection failure",
        "VPN connection is working",
        "VPN connection restored",
        "Laptop keyboard broken",
    ],
)
def test_distinct_issues_are_not_duplicates(
    engine,
    different_issue
):

    result = engine.compare(
        "VPN connection failure",
        different_issue
    )

    assert result.duplicate_candidate is False


def test_exact_match_preserved(engine):

    result = engine.compare(
        "VPN connection failure",
        "VPN CONNECTION FAILURE"
    )

    assert result.exact_match is True
    assert result.duplicate_candidate is True
    assert result.score == 1.0


def test_similarity_match_is_not_exact(engine):

    result = engine.compare(
        "VPN connection failure",
        "VPN connection is failing."
    )

    assert result.exact_match is False
    assert result.duplicate_candidate is True
    assert result.score == 1.0


def test_default_threshold_preserved(engine):

    assert engine.threshold == 0.85


def make_ticket(
    employee_id="EMP1025",
    status="Open"
):

    return {
        "ticket_id": "TKTTEST001",
        "employee_id": employee_id,
        "issue": "VPN connection failure",
        "category": "VPN",
        "priority": "High",
        "status": status,
    }


def test_detector_returns_similarity_candidate():

    detector = DuplicateDetector()

    result = detector.detect(
        employee_id="EMP1025",
        issue="VPN connection is failing.",
        existing_tickets=[make_ticket()]
    )

    assert result.duplicate_detected is True
    assert result.match_type == "similarity"
    assert result.similarity_score == 1.0
    assert result.candidates_checked == 1
    assert result.ticket["ticket_id"] == "TKTTEST001"


def test_detector_preserves_employee_isolation():

    detector = DuplicateDetector()

    result = detector.detect(
        employee_id="EMP1025",
        issue="VPN connection is failing.",
        existing_tickets=[
            make_ticket(employee_id="EMP1026")
        ]
    )

    assert result.duplicate_detected is False
    assert result.candidates_checked == 0


@pytest.mark.parametrize(
    "status",
    ["Closed", "Resolved", "Cancelled"]
)
def test_detector_excludes_resolved_tickets(status):

    detector = DuplicateDetector()

    result = detector.detect(
        employee_id="EMP1025",
        issue="VPN connection is failing.",
        existing_tickets=[
            make_ticket(status=status)
        ]
    )

    assert result.duplicate_detected is False
    assert result.candidates_checked == 0


@pytest.mark.parametrize(
    "status",
    ["Open", "In Progress", "Pending", "Reopened"]
)
def test_detector_includes_unresolved_tickets(status):

    detector = DuplicateDetector()

    result = detector.detect(
        employee_id="EMP1025",
        issue="VPN connection is failing.",
        existing_tickets=[
            make_ticket(status=status)
        ]
    )

    assert result.duplicate_detected is True
    assert result.match_type == "similarity"
    assert result.candidates_checked == 1
