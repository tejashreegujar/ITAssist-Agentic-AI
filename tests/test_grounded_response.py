import json

import pytest

from app.knowledge.grounding_contracts import (
    KnowledgeSource,
    GroundingContext,
    GeneratedKnowledgeAnswer,
    GroundedResponse
)

from app.knowledge.grounded_response import (
    GroundedResponseService,
    INSUFFICIENT_EVIDENCE_MESSAGE,
    INVALID_CITATION_MESSAGE,
    GENERATION_FAILURE_MESSAGE
)


# ==========================================
# Fake Structured LLM
# ==========================================

class FakeStructuredModel:

    def __init__(
        self,
        response=None,
        exception=None
    ):

        self.response = response
        self.exception = exception
        self.calls = 0
        self.last_messages = None

    def invoke(self, messages):

        self.calls += 1

        self.last_messages = messages

        if self.exception is not None:

            raise self.exception

        return self.response


# ==========================================
# Test Fixtures
# ==========================================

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
        query="How can I reset my VPN password?",
        sources=[source]
    )


@pytest.fixture
def valid_answer():

    return GeneratedKnowledgeAnswer(
        answer="Reset your VPN password.",
        cited_article_ids=["KB001"],
        insufficient_evidence=False
    )


def build_service(
    response=None,
    exception=None
):

    model = FakeStructuredModel(
        response=response,
        exception=exception
    )

    service = GroundedResponseService(
        model_factory=lambda schema: model
    )

    return service, model


# ==========================================
# Successful Response Tests
# ==========================================

def test_successful_grounded_response(
    context,
    valid_answer
):

    service, model = build_service(valid_answer)

    result = service.generate(context)

    assert isinstance(result, GroundedResponse)
    assert result.success is True
    assert result.status == "success"


def test_request_id_preserved(
    context,
    valid_answer
):

    service, _ = build_service(valid_answer)

    result = service.generate(context)

    assert result.request_id == "REQ-001"


def test_generated_answer_preserved(
    context,
    valid_answer
):

    service, _ = build_service(valid_answer)

    result = service.generate(context)

    assert result.answer == valid_answer.answer


def test_citation_validated(
    context,
    valid_answer
):

    service, _ = build_service(valid_answer)

    result = service.generate(context)

    assert result.citation_validated is True


def test_citation_count(
    context,
    valid_answer
):

    service, _ = build_service(valid_answer)

    result = service.generate(context)

    assert result.citation_count == 1


def test_trusted_citation_metadata(
    context,
    valid_answer
):

    service, _ = build_service(valid_answer)

    result = service.generate(context)

    citation = result.citations[0]

    assert citation.article_id == "KB001"
    assert citation.title == "VPN Password Reset"
    assert citation.version == 1
    assert citation.source == "data/knowledge_base.json"
    assert citation.relevance_score == 0.92


def test_success_has_no_error_code(
    context,
    valid_answer
):

    service, _ = build_service(valid_answer)

    result = service.generate(context)

    assert result.error_code is None


def test_llm_called_once(
    context,
    valid_answer
):

    service, model = build_service(valid_answer)

    service.generate(context)

    assert model.calls == 1


def test_dictionary_response_supported(context):

    service, _ = build_service({
        "answer": "Reset your VPN password.",
        "cited_article_ids": ["KB001"],
        "insufficient_evidence": False
    })

    result = service.generate(context)

    assert result.success


# ==========================================
# Citation Validation Tests
# ==========================================

@pytest.mark.parametrize(
    "citation_ids",
    [
        ["KB999"],
        ["KB001", "KB999"],
        ["KB002"],
        []
    ]
)
def test_invalid_citations_rejected(
    context,
    citation_ids
):

    service, _ = build_service({
        "answer": "Unverified answer.",
        "cited_article_ids": citation_ids,
        "insufficient_evidence": False
    })

    result = service.generate(context)

    assert result.success is False

    assert result.status == "invalid_citations"

    assert result.citation_validated is False

    assert result.citations == []

    assert (
        result.error_code
        == "KNOWLEDGE_INVALID_CITATIONS"
    )


def test_invalid_answer_not_exposed(context):

    unsafe_answer = "UNVERIFIED_GENERATED_CONTENT"

    service, _ = build_service({
        "answer": unsafe_answer,
        "cited_article_ids": ["KB999"],
        "insufficient_evidence": False
    })

    result = service.generate(context)

    assert result.answer == INVALID_CITATION_MESSAGE

    assert unsafe_answer not in result.answer


def test_duplicate_citations_normalized(context):

    service, _ = build_service({
        "answer": "Reset your VPN password.",
        "cited_article_ids": [
            "KB001",
            "kb001",
            " KB001 "
        ],
        "insufficient_evidence": False
    })

    result = service.generate(context)

    assert result.success

    assert result.citation_count == 1


def test_multiple_valid_citations(source):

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

    service, _ = build_service({
        "answer": "Supported IT instructions.",
        "cited_article_ids": ["KB002", "KB001"],
        "insufficient_evidence": False
    })

    result = service.generate(context)

    assert result.success

    assert result.citation_count == 2

    assert [
        citation.article_id
        for citation in result.citations
    ] == ["KB002", "KB001"]


# ==========================================
# Insufficient Evidence Tests
# ==========================================

def test_insufficient_evidence(context):

    service, _ = build_service({
        "answer": "Not enough information.",
        "cited_article_ids": [],
        "insufficient_evidence": True
    })

    result = service.generate(context)

    assert result.status == "insufficient_evidence"

    assert result.answer == INSUFFICIENT_EVIDENCE_MESSAGE

    assert result.citations == []

    assert result.error_code is None


def test_insufficient_evidence_discards_citations(
    context
):

    service, _ = build_service({
        "answer": "Unverified partial instructions.",
        "cited_article_ids": ["KB001"],
        "insufficient_evidence": True
    })

    result = service.generate(context)

    assert result.status == "insufficient_evidence"

    assert result.citations == []

    assert result.citation_validated is False

    assert (
        result.answer
        == INSUFFICIENT_EVIDENCE_MESSAGE
    )


# ==========================================
# Structured Output Validation Tests
# ==========================================

@pytest.mark.parametrize(
    "raw_response",
    [
        None,
        "Unstructured response",
        {},
        {
            "answer": "",
            "cited_article_ids": ["KB001"],
            "insufficient_evidence": False
        },
        {
            "answer": "VPN instructions",
            "cited_article_ids": ["KB001"],
            "insufficient_evidence": False,
            "unexpected_field": "not allowed"
        }
    ]
)
def test_invalid_structured_output(
    context,
    raw_response
):

    service, _ = build_service(raw_response)

    result = service.generate(context)

    assert result.status == "generation_failed"

    assert (
        result.error_code
        == "GROUNDING_INVALID_STRUCTURED_OUTPUT"
    )

    assert result.citations == []


def test_modified_generated_answer_rejected(
    context,
    valid_answer
):

    invalid_answer = valid_answer.model_copy(
        update={"answer": ""}
    )

    service, _ = build_service(invalid_answer)

    result = service.generate(context)

    assert result.status == "generation_failed"


# ==========================================
# Exception Handling Tests
# ==========================================

def test_llm_exception_handled(context):

    service, _ = build_service(
        exception=RuntimeError("Provider error")
    )

    result = service.generate(context)

    assert result.status == "generation_failed"

    assert (
        result.error_code
        == "GROUNDING_GENERATION_FAILED"
    )


def test_llm_timeout_handled(context):

    service, _ = build_service(
        exception=TimeoutError("Request timed out")
    )

    result = service.generate(context)

    assert result.answer == GENERATION_FAILURE_MESSAGE

    assert result.success is False


def test_sensitive_exception_not_exposed(context):

    secret = "FAKE_SECRET_FOR_UNIT_TEST"

    service, _ = build_service(
        exception=RuntimeError(secret)
    )

    result = service.generate(context)

    assert secret not in result.answer


def test_model_factory_failure(context):

    def failing_factory(schema):

        raise RuntimeError("Model configuration error")

    service = GroundedResponseService(
        model_factory=failing_factory
    )

    result = service.generate(context)

    assert result.status == "generation_failed"


# ==========================================
# Context Validation Tests
# ==========================================

def test_invalid_context_bypasses_llm(valid_answer):

    service, model = build_service(valid_answer)

    result = service.generate(None)

    assert result.status == "generation_failed"

    assert (
        result.error_code
        == "GROUNDING_INVALID_CONTEXT"
    )

    assert model.calls == 0


def test_modified_context_bypasses_llm(
    context,
    valid_answer
):

    invalid_context = context.model_copy(
        update={"sources": []}
    )

    service, model = build_service(valid_answer)

    result = service.generate(invalid_context)

    assert result.status == "generation_failed"

    assert model.calls == 0


# ==========================================
# Prompt Integration Tests
# ==========================================

def test_grounding_messages_sent(
    context,
    valid_answer
):

    service, model = build_service(valid_answer)

    service.generate(context)

    assert len(model.last_messages) == 2

    assert model.last_messages[0].type == "system"

    assert model.last_messages[1].type == "human"


def test_only_allowed_evidence_sent(
    context,
    valid_answer
):

    service, model = build_service(valid_answer)

    service.generate(context)

    payload = json.loads(
        model.last_messages[1].content
    )

    assert payload["allowed_article_ids"] == ["KB001"]

    assert len(payload["knowledge_sources"]) == 1


def test_structured_schema_used(
    context,
    valid_answer
):

    schemas = []

    def factory(schema):

        schemas.append(schema)

        return FakeStructuredModel(valid_answer)

    service = GroundedResponseService(
        model_factory=factory
    )

    service.generate(context)

    assert schemas == [GeneratedKnowledgeAnswer]


# ==========================================
# Serialization and Isolation Tests
# ==========================================

def test_response_serialization(
    context,
    valid_answer
):

    service, _ = build_service(valid_answer)

    result = service.generate(context)

    serialized = json.loads(
        result.model_dump_json()
    )

    assert serialized["status"] == "success"

    assert serialized["citation_validated"] is True

    assert (
        serialized["citations"][0]["article_id"]
        == "KB001"
    )


def test_original_context_not_modified(
    context,
    valid_answer
):

    original = context.model_dump()

    service, _ = build_service(valid_answer)

    service.generate(context)

    assert context.model_dump() == original


def test_cross_request_citation_isolation(
    context,
    source,
    valid_answer
):

    service, _ = build_service(valid_answer)

    first_result = service.generate(context)

    second_context = GroundingContext(
        request_id="REQ-002",
        query="Laptop support",
        sources=[
            source.model_copy(
                update={
                    "article_id": "KB002",
                    "title": "Laptop Troubleshooting"
                }
            )
        ]
    )

    second_result = service.generate(
        second_context
    )

    assert first_result.success

    assert second_result.success is False

    assert second_result.status == "invalid_citations"