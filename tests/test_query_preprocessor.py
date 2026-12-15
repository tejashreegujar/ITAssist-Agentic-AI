
import pytest

from app.knowledge.preprocessor import (
    normalize_text,
    tokenize,
    preprocess_query
)


def test_text_normalization():

    result = normalize_text(
        "  VPN   PASSWORD  "
    )

    assert result == "vpn password"


def test_tokenization():

    result = tokenize(
        "VPN password, reset!"
    )

    assert result == {
        "vpn",
        "password",
        "reset"
    }


def test_stop_word_removal():

    result = preprocess_query(
        "How can I reset my VPN password?"
    )

    assert set(result.tokens) == {
        "vpn",
        "password",
        "reset"
    }


def test_duplicate_token_removal():

    result = preprocess_query(
        "VPN VPN vpn password"
    )

    assert result.token_count == 2


def test_empty_query():

    result = preprocess_query("")

    assert result.is_empty is True


def test_whitespace_query():

    result = preprocess_query("   ")

    assert result.is_empty is True


def test_stop_words_only():

    result = preprocess_query(
        "how can I"
    )

    assert result.is_empty is True


def test_negation_preserved():

    result = preprocess_query(
        "VPN is not working"
    )

    assert "not" in result.tokens


def test_contraction_normalization():

    result = preprocess_query(
        "I can't access email"
    )

    assert "cannot" in result.tokens


def test_invalid_query_type():

    with pytest.raises(ValueError):

        preprocess_query(None)
