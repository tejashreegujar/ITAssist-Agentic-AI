import pytest

from app.tickets.similarity import (
    TicketSimilarityEngine
)


@pytest.fixture
def engine():

    return TicketSimilarityEngine()


@pytest.mark.parametrize(
    "first, second",
    [
        (
            "VPN connection failure",
            "VPN connection failure"
        ),
        (
            "VPN connection failure",
            "Unable to connect to VPN"
        ),
        (
            "VPN connection failure",
            "VPN is not connecting"
        ),
        (
            "VPN connection failure",
            "Cannot connect to VPN"
        ),
        (
            "VPN connection failure",
            "VPN connection failed"
        ),
        (
            "Outlook email is not working",
            "Outlook email stopped working"
        ),
        (
            "Wi-Fi connection failure",
            "Unable to connect to WiFi"
        ),
        (
            "Outlook not sending email",
            "Outlook unable to send email"
        )
    ]
)
def test_duplicate_candidates(
    engine,
    first,
    second
):

    result = engine.compare(first, second)

    assert result.duplicate_candidate is True

    assert result.score >= 0.85


@pytest.mark.parametrize(
    "first, second",
    [
        (
            "VPN connection failure",
            "VPN password reset"
        ),
        (
            "VPN connection failure",
            "WiFi connection failure"
        ),
        (
            "Laptop keyboard is broken",
            "Laptop battery is broken"
        ),
        (
            "Outlook not sending email",
            "Outlook not receiving email"
        ),
        (
            "VPN connection failure",
            "Printer is not working"
        ),
        (
            "VPN connection failure",
            "VPN connection failure resolved"
        ),
        (
            "Laptop",
            "Laptop monitor"
        )
    ]
)
def test_different_issues(
    engine,
    first,
    second
):

    result = engine.compare(first, second)

    assert result.duplicate_candidate is False


def test_exact_match(engine):

    result = engine.compare(
        "VPN connection failure",
        "  vpn CONNECTION failure  "
    )

    assert result.exact_match is True

    assert result.score == 1.0

    assert result.reason == "EXACT_MATCH"


def test_empty_issue(engine):

    result = engine.compare(
        "",
        "VPN connection failure"
    )

    assert result.score == 0.0

    assert result.duplicate_candidate is False


def test_both_empty(engine):

    result = engine.compare("", "")

    assert result.duplicate_candidate is False


def test_score_range(engine):

    result = engine.compare(
        "VPN connection failure",
        "Laptop keyboard broken"
    )

    assert 0 <= result.score <= 1

    assert 0 <= result.lexical_score <= 1

    assert 0 <= result.sequence_score <= 1


def test_custom_threshold():

    engine = TicketSimilarityEngine(
        threshold=0.95
    )

    result = engine.compare(
        "VPN connection failure",
        "Unable to connect to VPN"
    )

    assert result.duplicate_candidate is True


@pytest.mark.parametrize(
    "threshold",
    [-1, 0, 1.1]
)
def test_invalid_threshold(threshold):

    with pytest.raises(ValueError):

        TicketSimilarityEngine(
            threshold=threshold
        )


def test_different_problem_types(engine):

    result = engine.compare(
        "Outlook not sending email",
        "Outlook not receiving email"
    )

    assert result.duplicate_candidate is False

    assert result.reason == (
        "DIFFERENT_PROBLEM_TYPES"
    )


def test_no_shared_context(engine):

    result = engine.compare(
        "VPN connection failure",
        "WiFi connection failure"
    )

    assert result.duplicate_candidate is False

    assert result.reason == "NO_SHARED_CONTEXT"


def test_canonicalization(engine):

    result = engine.canonicalize(
        "I am unable to connect to my VPN"
    )

    assert result == "connectionfailure vpn"


def test_invalid_input(engine):

    with pytest.raises(ValueError):

        engine.compare(
            None,
            "VPN connection failure"
        )


def test_similarity_symmetry(engine):

    first = "VPN connection failure"
    second = "Unable to connect to VPN"

    forward = engine.compare(first, second)
    backward = engine.compare(second, first)

    assert forward.score == backward.score

    assert (
        forward.duplicate_candidate
        == backward.duplicate_candidate
    )