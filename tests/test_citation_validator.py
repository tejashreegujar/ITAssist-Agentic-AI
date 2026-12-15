import json

import pytest

from app.knowledge.grounding_contracts import (
    KnowledgeSource,
    GroundingContext
)

from app.knowledge.citation_validator import (
    CitationValidator,
    CitationValidationResult
)


@pytest.fixture
def validator():

    return CitationValidator()


@pytest.fixture
def source():

    return KnowledgeSource(
        article_id="KB001",
        title="VPN Password Reset",
        content="Reset your VPN password.",
        version=1,
        source="data/knowledge_base.json",
        relevance_score=0.92,
        query_coverage=1.0
    )


@pytest.fixture
def context(source):

    return GroundingContext(
        request_id="REQ-001",
        query="VPN password reset",
        sources=[source]
    )


# ==========================================
# Successful Validation Tests
# ==========================================

def test_valid_single_citation(validator, context):

    result = validator.validate(
        context,
        ["KB001"]
    )

    assert isinstance(
        result,
        CitationValidationResult
    )

    assert result.valid is True
    assert result.reason_code == "VALID_CITATIONS"


def test_request_id_preserved(validator, context):

    result = validator.validate(context, ["KB001"])

    assert result.request_id == "REQ-001"


def test_citation_count(validator, context):

    result = validator.validate(context, ["KB001"])

    assert result.citation_count == 1


def test_citation_ids(validator, context):

    result = validator.validate(context, ["KB001"])

    assert result.citation_ids == ("KB001",)


def test_trusted_title_resolved(validator, context):

    result = validator.validate(context, ["KB001"])

    assert (
        result.citations[0].title
        == "VPN Password Reset"
    )


def test_trusted_version_resolved(validator, context):

    result = validator.validate(context, ["KB001"])

    assert result.citations[0].version == 1


def test_trusted_source_resolved(validator, context):

    result = validator.validate(context, ["KB001"])

    assert (
        result.citations[0].source
        == "data/knowledge_base.json"
    )


def test_citation_reference(validator, context):

    result = validator.validate(context, ["KB001"])

    assert (
        result.citations[0].reference
        == "KB001 (version 1)"
    )


# ==========================================
# Normalization Tests
# ==========================================

def test_lowercase_citation(validator, context):

    result = validator.validate(context, ["kb001"])

    assert result.valid
    assert result.citation_ids == ("KB001",)


def test_whitespace_normalization(validator, context):

    result = validator.validate(
        context,
        ["  KB001  "]
    )

    assert result.valid
    assert result.citation_ids == ("KB001",)


def test_duplicate_citations_removed(validator, context):

    result = validator.validate(
        context,
        ["KB001", "kb001", " KB001 "]
    )

    assert result.valid
    assert result.citation_count == 1
    assert result.duplicate_count == 2


def test_tuple_citations_supported(validator, context):

    result = validator.validate(
        context,
        ("KB001",)
    )

    assert result.valid


# ==========================================
# Unauthorized Citation Tests
# ==========================================

def test_unknown_citation_rejected(validator, context):

    result = validator.validate(context, ["KB999"])

    assert result.valid is False

    assert (
        result.reason_code
        == "UNAUTHORIZED_CITATION"
    )


def test_mixed_citations_rejected(validator, context):

    result = validator.validate(
        context,
        ["KB001", "KB999"]
    )

    assert result.valid is False
    assert result.citation_count == 0


def test_invalid_article_ids_reported(
    validator,
    context
):

    result = validator.validate(
        context,
        ["KB999", "KB888"]
    )

    assert result.invalid_article_ids == (
        "KB999",
        "KB888"
    )


def test_article_outside_context_rejected(
    validator,
    context
):

    # KB002 may exist in the knowledge base,
    # but is not part of this request's context.

    result = validator.validate(context, ["KB002"])

    assert result.valid is False


# ==========================================
# Invalid Input Tests
# ==========================================

def test_missing_citations_rejected(
    validator,
    context
):

    result = validator.validate(context, [])

    assert result.valid is False

    assert (
        result.reason_code
        == "MISSING_CITATIONS"
    )


def test_empty_citation_id_rejected(
    validator,
    context
):

    result = validator.validate(context, [" "])

    assert result.valid is False

    assert (
        result.reason_code
        == "INVALID_CITATION_FORMAT"
    )


def test_non_string_citation_rejected(
    validator,
    context
):

    result = validator.validate(context, [123])

    assert result.valid is False


def test_string_instead_of_list_rejected(
    validator,
    context
):

    result = validator.validate(context, "KB001")

    assert result.valid is False


def test_malformed_citation_rejected(
    validator,
    context
):

    result = validator.validate(
        context,
        ["KB001<script>"]
    )

    assert result.valid is False


def test_citation_limit_enforced(
    validator,
    context
):

    result = validator.validate(
        context,
        ["KB001"] * 21
    )

    assert result.valid is False

    assert (
        result.reason_code
        == "TOO_MANY_CITATIONS"
    )


# ==========================================
# Context Validation Tests
# ==========================================

def test_invalid_context_rejected(validator):

    result = validator.validate(
        None,
        ["KB001"]
    )

    assert result.valid is False

    assert result.reason_code == "INVALID_CONTEXT"


def test_modified_context_rejected(
    validator,
    context
):

    invalid_context = context.model_copy(
        update={"sources": []}
    )

    result = validator.validate(
        invalid_context,
        ["KB001"]
    )

    assert result.valid is False

    assert result.reason_code == "INVALID_CONTEXT"


# ==========================================
# Multiple Source Tests
# ==========================================

def test_multiple_valid_citations(
    validator,
    source
):

    second_source = source.model_copy(
        update={
            "article_id": "KB002",
            "title": "Laptop Troubleshooting"
        }
    )

    context = GroundingContext(
        request_id="REQ-002",
        query="IT support",
        sources=[source, second_source]
    )

    result = validator.validate(
        context,
        ["KB001", "KB002"]
    )

    assert result.valid
    assert result.citation_count == 2


def test_citation_order_preserved(
    validator,
    source
):

    second_source = source.model_copy(
        update={"article_id": "KB002"}
    )

    context = GroundingContext(
        request_id="REQ-003",
        query="IT support",
        sources=[source, second_source]
    )

    result = validator.validate(
        context,
        ["KB002", "KB001"]
    )

    assert result.citation_ids == (
        "KB002",
        "KB001"
    )


# ==========================================
# Serialization and Determinism Tests
# ==========================================

def test_result_serialization(
    validator,
    context
):

    result = validator.validate(context, ["KB001"])

    serialized = json.dumps(result.to_dict())

    restored = json.loads(serialized)

    assert restored["valid"] is True
    assert restored["citation_count"] == 1
    assert restored["citation_ids"] == ["KB001"]


def test_rejected_result_has_no_resolved_citations(
    validator,
    context
):

    result = validator.validate(
        context,
        ["KB001", "KB999"]
    )

    assert result.citations == ()
    assert result.citation_ids == ()


def test_validation_is_deterministic(
    validator,
    context
):

    first = validator.validate(context, ["KB001"])

    second = validator.validate(context, ["KB001"])

    assert first.to_dict() == second.to_dict()


def test_original_context_not_modified(
    validator,
    context
):

    original = context.model_dump()

    validator.validate(
        context,
        ["kb001", "KB001"]
    )

    assert context.model_dump() == original