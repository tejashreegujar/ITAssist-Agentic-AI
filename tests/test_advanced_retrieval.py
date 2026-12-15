
import importlib

import pytest


search_module = importlib.import_module(
    "app.tools.knowledge_search"
)


@pytest.fixture
def sample_articles():

    return [

        {
            "article_id": "KB001",
            "title": "VPN Password Reset",
            "category": "VPN",
            "keywords": [
                "vpn",
                "password",
                "reset"
            ],
            "content": "Reset your VPN password.",
            "version": 1,
            "source": "test",
            "status": "published",
            "updated_at": None
        },

        {
            "article_id": "KB002",
            "title": "Laptop Troubleshooting",
            "category": "Hardware",
            "keywords": [
                "laptop",
                "restart"
            ],
            "content": "Restart your laptop.",
            "version": 1,
            "source": "test",
            "status": "published",
            "updated_at": None
        },

        {
            "article_id": "KB004",
            "title": "WiFi Connectivity",
            "category": "Network",
            "keywords": [
                "wifi",
                "network"
            ],
            "content": "Check network connectivity.",
            "version": 1,
            "source": "test",
            "status": "published",
            "updated_at": None
        }

    ]


@pytest.fixture
def mock_knowledge_base(
    monkeypatch,
    sample_articles
):

    monkeypatch.setattr(
        search_module,
        "load_knowledge_base",
        lambda: sample_articles
    )

    return sample_articles


def test_correct_article_ranked_first(
    mock_knowledge_base
):

    results = search_module.knowledge_search(
        "VPN password reset"
    )

    assert results[0]["article_id"] == "KB001"


def test_natural_language_query(
    mock_knowledge_base
):

    results = search_module.knowledge_search(
        "How can I reset my VPN password?"
    )

    assert results[0]["article_id"] == "KB001"

    assert results[0]["query_coverage"] == 1.0


def test_unknown_query(
    mock_knowledge_base
):

    results = search_module.knowledge_search(
        "zebratestxyz"
    )

    assert results == []


def test_stop_words_only_query(
    mock_knowledge_base
):

    results = search_module.knowledge_search(
        "how can I"
    )

    assert results == []


def test_weak_match_rejected_by_acceptance_policy(
    mock_knowledge_base
):

    results = search_module.knowledge_search(
        "How do I configure a quantum network adapter?"
    )

    assert results == []

def test_top_k_limit(mock_knowledge_base):

    results = search_module.knowledge_search(
        "VPN password reset",
        top_k=1
    )

    assert len(results) == 1
    assert results[0]["article_id"] == "KB001"
    assert results[0]["acceptance"]["accepted"] is True

def test_top_k_truncates_multiple_accepted_articles(
    monkeypatch
):

    article = {
        "article_id": "KB001",
        "title": "VPN Password Reset",
        "category": "VPN",
        "keywords": ["vpn", "password", "reset"],
        "content": "Reset your VPN password.",
        "version": 1,
        "source": "test",
        "status": "published",
        "updated_at": None
    }

    articles = [
        article,
        {**article, "article_id": "KB002"},
        {**article, "article_id": "KB003"}
    ]

    monkeypatch.setattr(
        search_module,
        "load_knowledge_base",
        lambda: articles
    )

    all_results = search_module.knowledge_search(
        "VPN password reset",
        top_k=3
    )

    limited_results = search_module.knowledge_search(
        "VPN password reset",
        top_k=1
    )

    assert len(all_results) == 3
    assert len(limited_results) == 1

    assert limited_results[0]["article_id"] == "KB001"

def test_top_k_does_not_bypass_acceptance_policy(
    mock_knowledge_base
):

    results = search_module.knowledge_search(
        "vpn laptop network",
        top_k=1
    )

    assert results == []

def test_invalid_top_k(
    mock_knowledge_base
):

    with pytest.raises(ValueError):

        search_module.knowledge_search(
            "VPN",
            top_k=0
        )


def test_metadata_preserved(
    mock_knowledge_base
):

    result = search_module.knowledge_search(
        "VPN password"
    )[0]

    assert result["version"] == 1

    assert result["source"] == "test"

    assert result["status"] == "published"


def test_scoring_diagnostics(
    mock_knowledge_base
):

    result = search_module.knowledge_search(
        "VPN password"
    )[0]

    assert "score_breakdown" in result

    assert "matched_terms" in result

    assert "unmatched_terms" in result

    assert "query_coverage" in result


def test_deterministic_tie_breaker(
    mock_knowledge_base
):

    duplicate = dict(
        mock_knowledge_base[0]
    )

    duplicate["article_id"] = "KB000"

    mock_knowledge_base.append(duplicate)

    results = search_module.knowledge_search(
        "VPN password reset"
    )

    assert results[0]["article_id"] == "KB000"

    assert results[1]["article_id"] == "KB001"

@pytest.mark.parametrize(
    "query, expected_ids",
    [
        (
            "VPN password reset",
            ["KB001"]
        ),
        (
            "How can I reset my VPN password?",
            ["KB001"]
        ),
        (
            "My laptop is not working",
            ["KB002"]
        ),
        (
            "I cannot access my email",
            ["KB003"]
        ),
        (
            "WiFi connectivity issue",
            ["KB004"]
        ),
        (
            "How do I configure a quantum network adapter?",
            []
        ),
        (
            "Unknown knowledge query",
            []
        )
    ]
)
def test_phase54_real_knowledge_base(
    query,
    expected_ids
):

    from app.tools.knowledge_search import (
        knowledge_search
    )

    results = knowledge_search(query)

    actual_ids = [
        article["article_id"]
        for article in results
    ]

    assert actual_ids == expected_ids

    for article in results:

        assert article["acceptance"]["accepted"] is True