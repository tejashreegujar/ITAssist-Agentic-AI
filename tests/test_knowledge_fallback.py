from app.knowledge.fallback import (
    KnowledgeFallbackService
)


def test_no_match_returns_message():

    response = KnowledgeFallbackService.no_match()

    assert isinstance(response, str)
    assert response.strip()


def test_no_match_explains_missing_knowledge():

    response = KnowledgeFallbackService.no_match()

    assert "relevant" in response.lower()
    assert "knowledge base" in response.lower()


def test_no_match_requests_more_details():

    response = KnowledgeFallbackService.no_match()

    assert "more details" in response.lower()


def test_no_match_offers_ticket_creation():

    response = KnowledgeFallbackService.no_match()

    assert "support ticket" in response.lower()


def test_retrieval_failure_returns_message():

    response = KnowledgeFallbackService.retrieval_failed()

    assert isinstance(response, str)
    assert response.strip()


def test_retrieval_failure_explains_unavailability():

    response = KnowledgeFallbackService.retrieval_failed()

    assert "temporarily unavailable" in response.lower()


def test_fallback_is_deterministic():

    first = KnowledgeFallbackService.no_match()
    second = KnowledgeFallbackService.no_match()

    assert first == second


def test_failure_and_no_match_are_distinct():

    assert (
        KnowledgeFallbackService.no_match()
        != KnowledgeFallbackService.retrieval_failed()
    )