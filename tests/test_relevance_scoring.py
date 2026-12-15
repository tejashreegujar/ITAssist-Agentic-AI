
import pytest

from pydantic import ValidationError

from app.knowledge.preprocessor import (
    preprocess_query
)

from app.knowledge.scoring import (
    RelevanceScorer
)

from app.knowledge.settings import (
    RetrievalSettings
)


@pytest.fixture
def sample_article():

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
            "Reset your VPN password."
        )

    }


def test_relevance_score_range(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query("VPN password reset"),
        sample_article
    )

    assert 0 <= result.relevance_score <= 1


def test_exact_match_score(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query("VPN password reset"),
        sample_article
    )

    assert result.relevance_score == pytest.approx(
        0.92
    )


def test_full_query_coverage(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query("VPN password reset"),
        sample_article
    )

    assert result.query_coverage == 1.0


def test_partial_query_coverage(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query("VPN quantum"),
        sample_article
    )

    assert result.query_coverage == 0.5


def test_no_matching_terms(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query("quantum adapter"),
        sample_article
    )

    assert result.relevance_score == 0.0

    assert result.query_coverage == 0.0


def test_matched_terms(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query("VPN password"),
        sample_article
    )

    assert set(result.matched_terms) == {
        "vpn",
        "password"
    }


def test_unmatched_terms(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query("VPN quantum"),
        sample_article
    )

    assert result.unmatched_terms == (
        "quantum",
    )


def test_empty_query_scoring(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query(""),
        sample_article
    )

    assert result.relevance_score == 0.0


def test_strong_match_ranks_higher(sample_article):

    scorer = RelevanceScorer()

    strong = scorer.score(
        preprocess_query("VPN password reset"),
        sample_article
    )

    weak = scorer.score(
        preprocess_query("VPN quantum adapter"),
        sample_article
    )

    assert (
        strong.relevance_score
        > weak.relevance_score
    )


def test_invalid_field_weights():

    with pytest.raises(ValidationError):

        RetrievalSettings(
            title_weight=0.90
        )


def test_invalid_final_weights():

    with pytest.raises(ValidationError):

        RetrievalSettings(
            coverage_weight=0.90
        )


def test_score_serialization(sample_article):

    scorer = RelevanceScorer()

    result = scorer.score(
        preprocess_query("VPN password"),
        sample_article
    )

    data = result.to_dict()

    assert "relevance_score" in data

    assert "query_coverage" in data

    assert isinstance(
        data["matched_terms"],
        list
    )
