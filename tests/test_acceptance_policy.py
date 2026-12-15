import pytest

from pydantic import ValidationError

from app.knowledge.acceptance_policy import (
    RelevanceAcceptancePolicy
)

from app.knowledge.preprocessor import (
    preprocess_query
)

from app.knowledge.scoring import (
    RelevanceScorer
)

from app.knowledge.settings import (
    AcceptanceSettings
)


@pytest.fixture
def policy():

    return RelevanceAcceptancePolicy()


@pytest.fixture
def scorer():

    return RelevanceScorer()


@pytest.fixture
def vpn_article():

    return {
        "article_id": "KB001",
        "title": "VPN Password Reset",
        "category": "VPN",
        "keywords": [
            "vpn",
            "password",
            "reset"
        ],
        "content": (
            "Reset your VPN password. "
            "Verify your registered email."
        )
    }


@pytest.fixture
def laptop_article():

    return {
        "article_id": "KB002",
        "title": "Laptop Troubleshooting",
        "category": "Hardware",
        "keywords": ["laptop"],
        "content": (
            "Restart your laptop and "
            "contact IT support."
        )
    }


@pytest.fixture
def wifi_article():

    return {
        "article_id": "KB004",
        "title": "WiFi Connectivity",
        "category": "Network",
        "keywords": [
            "wifi",
            "network",
            "connectivity"
        ],
        "content": (
            "Reconnect to the company network "
            "and restart your network adapter."
        )
    }


def evaluate(policy, scorer, query, article):

    processed_query = preprocess_query(query)

    score = scorer.score(
        query=processed_query,
        article=article
    )

    return policy.evaluate(
        query=processed_query,
        article=article,
        score=score
    )


def test_exact_match_accepted(
    policy, scorer, vpn_article
):

    result = evaluate(
        policy,
        scorer,
        "VPN password reset",
        vpn_article
    )

    assert result.accepted is True
    assert result.reason_code == "ACCEPTED"


def test_natural_language_query_accepted(
    policy, scorer, vpn_article
):

    result = evaluate(
        policy,
        scorer,
        "How can I reset my VPN password?",
        vpn_article
    )

    assert result.accepted is True
    assert result.meaningful_coverage == 1.0


def test_laptop_troubleshooting_accepted(
    policy, scorer, laptop_article
):

    result = evaluate(
        policy,
        scorer,
        "My laptop is not working",
        laptop_article
    )

    assert result.accepted is True
    assert result.meaningful_coverage == 1.0


def test_generic_terms_excluded_from_acceptance(
    policy, scorer, laptop_article
):

    result = evaluate(
        policy,
        scorer,
        "My laptop is not working",
        laptop_article
    )

    assert result.meaningful_terms == ("laptop",)


def test_quantum_query_rejected(
    policy, scorer, wifi_article
):

    result = evaluate(
        policy,
        scorer,
        "How do I configure a quantum network adapter?",
        wifi_article
    )

    assert result.accepted is False

    assert result.reason_code == (
        "INSUFFICIENT_MEANINGFUL_COVERAGE"
    )


def test_unknown_query_rejected(
    policy, scorer, vpn_article
):

    result = evaluate(
        policy,
        scorer,
        "zebratestxyz",
        vpn_article
    )

    assert result.accepted is False
    assert result.reason_code == "LOW_RELEVANCE_SCORE"


def test_generic_only_query_rejected(
    policy, scorer, laptop_article
):

    result = evaluate(
        policy,
        scorer,
        "not working issue problem",
        laptop_article
    )

    assert result.accepted is False
    assert result.reason_code == "NO_MEANINGFUL_TERMS"


def test_empty_query_rejected(
    policy, scorer, vpn_article
):

    result = evaluate(
        policy,
        scorer,
        "",
        vpn_article
    )

    assert result.accepted is False
    assert result.reason_code == "NO_MEANINGFUL_TERMS"


def test_content_only_match_rejected(
    policy, scorer, vpn_article
):

    result = evaluate(
        policy,
        scorer,
        "email",
        vpn_article
    )

    assert result.accepted is False

    assert result.reason_code == (
        "INSUFFICIENT_ANCHOR_EVIDENCE"
    )


def test_anchor_matches_returned(
    policy, scorer, vpn_article
):

    result = evaluate(
        policy,
        scorer,
        "VPN password reset",
        vpn_article
    )

    assert set(result.anchor_matches) == {
        "vpn",
        "password",
        "reset"
    }


def test_unmatched_meaningful_terms_returned(
    policy, scorer, wifi_article
):

    result = evaluate(
        policy,
        scorer,
        "quantum network adapter",
        wifi_article
    )

    assert "quantum" in result.unmatched_meaningful_terms


def test_relative_threshold_accepts_best_score(
    policy
):

    assert policy.passes_relative_threshold(
        candidate_score=0.80,
        best_score=0.80
    ) is True


def test_relative_threshold_rejects_weak_candidate(
    policy
):

    assert policy.passes_relative_threshold(
        candidate_score=0.20,
        best_score=0.80
    ) is False


def test_relative_threshold_boundary(policy):

    assert policy.passes_relative_threshold(
        candidate_score=0.65,
        best_score=1.0
    ) is True


def test_relative_threshold_zero_best_score(policy):

    assert policy.passes_relative_threshold(
        candidate_score=0.0,
        best_score=0.0
    ) is False


def test_invalid_minimum_relevance_setting():

    with pytest.raises(ValidationError):

        AcceptanceSettings(
            minimum_relevance_score=1.5
        )


def test_invalid_coverage_setting():

    with pytest.raises(ValidationError):

        AcceptanceSettings(
            minimum_meaningful_coverage=-0.5
        )


def test_invalid_anchor_setting():

    with pytest.raises(ValidationError):

        AcceptanceSettings(
            minimum_anchor_matches=0
        )


def test_acceptance_decision_serialization(
    policy, scorer, vpn_article
):

    result = evaluate(
        policy,
        scorer,
        "VPN password reset",
        vpn_article
    )

    data = result.to_dict()

    assert data["accepted"] is True
    assert data["reason_code"] == "ACCEPTED"

    assert isinstance(
        data["meaningful_terms"],
        list
    )

    assert isinstance(
        data["anchor_matches"],
        list
    )

    assert isinstance(
        data["unmatched_meaningful_terms"],
        list
    )


def test_custom_coverage_threshold(
    scorer, wifi_article
):

    custom_policy = RelevanceAcceptancePolicy(
        settings=AcceptanceSettings(
            minimum_meaningful_coverage=0.50
        )
    )

    result = evaluate(
        custom_policy,
        scorer,
        "quantum network adapter",
        wifi_article
    )

    assert result.accepted is True