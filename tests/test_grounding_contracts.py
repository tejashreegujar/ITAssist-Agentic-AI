import pytest

from pydantic import ValidationError

from app.knowledge.grounding_contracts import (
    KnowledgeSource,
    GroundingContext,
    GeneratedKnowledgeAnswer,
    KnowledgeCitation,
    GroundedResponse
)


@pytest.fixture
def knowledge_source():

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
def knowledge_citation():

    return KnowledgeCitation(
        article_id="KB001",
        title="VPN Password Reset",
        version=1,
        source="data/knowledge_base.json",
        relevance_score=0.92
    )


def test_valid_knowledge_source(knowledge_source):

    assert knowledge_source.article_id == "KB001"
    assert knowledge_source.version == 1
    assert knowledge_source.relevance_score == 0.92


def test_article_id_normalization(knowledge_source):

    data = knowledge_source.model_dump()
    data["article_id"] = " kb001 "

    source = KnowledgeSource(**data)

    assert source.article_id == "KB001"


def test_citation_reference(knowledge_source):

    assert knowledge_source.citation_reference == (
        "KB001 (version 1)"
    )


def test_invalid_relevance_score(knowledge_source):

    data = knowledge_source.model_dump()
    data["relevance_score"] = 1.5

    with pytest.raises(ValidationError):

        KnowledgeSource(**data)


def test_invalid_query_coverage(knowledge_source):

    data = knowledge_source.model_dump()
    data["query_coverage"] = -0.5

    with pytest.raises(ValidationError):

        KnowledgeSource(**data)


def test_invalid_document_version(knowledge_source):

    data = knowledge_source.model_dump()
    data["version"] = 0

    with pytest.raises(ValidationError):

        KnowledgeSource(**data)


def test_empty_document_content(knowledge_source):

    data = knowledge_source.model_dump()
    data["content"] = " "

    with pytest.raises(ValidationError):

        KnowledgeSource(**data)


def test_valid_grounding_context(knowledge_source):

    context = GroundingContext(
        request_id="REQ-001",
        query="VPN password reset",
        sources=[knowledge_source]
    )

    assert context.source_count == 1


def test_allowed_article_ids(knowledge_source):

    context = GroundingContext(
        request_id="REQ-001",
        query="VPN password reset",
        sources=[knowledge_source]
    )

    assert context.allowed_article_ids == {"KB001"}


def test_empty_grounding_sources():

    with pytest.raises(ValidationError):

        GroundingContext(
            request_id="REQ-001",
            query="VPN password reset",
            sources=[]
        )


def test_duplicate_grounding_sources(
    knowledge_source
):

    with pytest.raises(ValidationError):

        GroundingContext(
            request_id="REQ-001",
            query="VPN password reset",
            sources=[
                knowledge_source,
                knowledge_source
            ]
        )


def test_generated_answer_contract():

    result = GeneratedKnowledgeAnswer(
        answer="Reset your VPN password.",
        cited_article_ids=["KB001"],
        insufficient_evidence=False
    )

    assert result.cited_article_ids == ["KB001"]
    assert result.insufficient_evidence is False


def test_duplicate_citation_normalization():

    result = GeneratedKnowledgeAnswer(
        answer="Reset your VPN password.",
        cited_article_ids=[
            "KB001",
            " kb001 ",
            "KB001"
        ],
        insufficient_evidence=False
    )

    assert result.cited_article_ids == ["KB001"]


def test_empty_citation_id_rejected():

    with pytest.raises(ValidationError):

        GeneratedKnowledgeAnswer(
            answer="Reset your VPN password.",
            cited_article_ids=[" "],
            insufficient_evidence=False
        )


def test_successful_grounded_response(
    knowledge_citation
):

    result = GroundedResponse(
        request_id="REQ-001",
        answer="Reset your VPN password.",
        status="success",
        citations=[knowledge_citation],
        citation_validated=True
    )

    assert result.success is True
    assert result.citation_count == 1


def test_success_requires_citations():

    with pytest.raises(ValidationError):

        GroundedResponse(
            request_id="REQ-001",
            answer="Reset your VPN password.",
            status="success",
            citations=[],
            citation_validated=True
        )


def test_success_requires_validation(
    knowledge_citation
):

    with pytest.raises(ValidationError):

        GroundedResponse(
            request_id="REQ-001",
            answer="Reset your VPN password.",
            status="success",
            citations=[knowledge_citation],
            citation_validated=False
        )


def test_insufficient_evidence_response():

    result = GroundedResponse(
        request_id="REQ-001",
        answer="Insufficient knowledge evidence.",
        status="insufficient_evidence"
    )

    assert result.success is False
    assert result.citation_count == 0
    assert result.citation_validated is False


def test_invalid_citations_response():

    result = GroundedResponse(
        request_id="REQ-001",
        answer="Unable to validate citations.",
        status="invalid_citations",
        error_code="INVALID_KNOWLEDGE_CITATIONS"
    )

    assert result.success is False

    assert result.error_code == (
        "INVALID_KNOWLEDGE_CITATIONS"
    )


def test_grounded_response_serialization(
    knowledge_citation
):

    result = GroundedResponse(
        request_id="REQ-001",
        answer="Reset your VPN password.",
        status="success",
        citations=[knowledge_citation],
        citation_validated=True
    )

    data = result.model_dump(mode="json")

    assert data["status"] == "success"
    assert data["citations"][0]["article_id"] == "KB001"
    assert data["citations"][0]["version"] == 1