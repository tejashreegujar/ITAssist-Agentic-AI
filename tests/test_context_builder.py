import pytest

from app.knowledge.context_builder import (
    GroundedContextBuilder,
    GroundingContextError
)

from app.knowledge.grounding_contracts import (
    GroundingContext
)


@pytest.fixture
def builder():

    return GroundedContextBuilder()


@pytest.fixture
def sample_article():

    return {
        "article_id": "KB001",
        "title": "VPN Password Reset",
        "content": "Reset your VPN password.",
        "version": 1,
        "source": "data/knowledge_base.json",
        "status": "published",
        "relevance_score": 0.92,
        "query_coverage": 1.0,
        "acceptance": {
            "accepted": True,
            "reason_code": "ACCEPTED"
        }
    }


@pytest.fixture
def tool_result(sample_article):

    return {
        "tool": "knowledge_search",
        "results": [sample_article],
        "metadata": {
            "status": "success",
            "success": True,
            "result_count": 1
        }
    }


def build_context(builder, tool_result):

    return builder.build(
        request_id="REQ-001",
        query="VPN password reset",
        tool_result=tool_result
    )


# ==========================================
# Valid Context Tests
# ==========================================

def test_valid_grounding_context(
    builder,
    tool_result
):

    context = build_context(builder, tool_result)

    assert isinstance(context, GroundingContext)
    assert context.source_count == 1


def test_request_metadata_preserved(
    builder,
    tool_result
):

    context = build_context(builder, tool_result)

    assert context.request_id == "REQ-001"
    assert context.query == "VPN password reset"


def test_article_metadata_preserved(
    builder,
    tool_result
):

    context = build_context(builder, tool_result)

    source = context.sources[0]

    assert source.article_id == "KB001"
    assert source.title == "VPN Password Reset"
    assert source.version == 1
    assert source.relevance_score == 0.92
    assert source.query_coverage == 1.0
    assert source.source == "data/knowledge_base.json"


def test_allowed_article_ids(
    builder,
    tool_result
):

    context = build_context(builder, tool_result)

    assert context.allowed_article_ids == {"KB001"}


def test_unnecessary_metadata_excluded(
    builder,
    tool_result
):

    tool_result["results"][0]["internal_id"] = 123

    context = build_context(builder, tool_result)

    source_data = context.sources[0].model_dump()

    assert "internal_id" not in source_data
    assert "acceptance" not in source_data


# ==========================================
# Invalid Retrieval Result Tests
# ==========================================

def test_invalid_tool_result(builder):

    with pytest.raises(GroundingContextError):

        build_context(builder, None)


def test_wrong_operation_rejected(
    builder,
    tool_result
):

    tool_result["tool"] = "ticket_lookup"

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_missing_metadata_rejected(
    builder,
    tool_result
):

    del tool_result["metadata"]

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_no_match_rejected(
    builder,
    tool_result
):

    tool_result["metadata"]["status"] = "no_match"
    tool_result["results"] = []
    tool_result["metadata"]["result_count"] = 0

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_failed_retrieval_rejected(
    builder,
    tool_result
):

    tool_result["metadata"]["status"] = "failed"
    tool_result["metadata"]["success"] = False

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_empty_articles_rejected(
    builder,
    tool_result
):

    tool_result["results"] = []

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_inconsistent_result_count_rejected(
    builder,
    tool_result
):

    tool_result["metadata"]["result_count"] = 5

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


# ==========================================
# Article Validation Tests
# ==========================================

def test_unpublished_article_rejected(
    builder,
    tool_result
):

    tool_result["results"][0]["status"] = "draft"

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_unaccepted_article_rejected(
    builder,
    tool_result
):

    tool_result["results"][0]["acceptance"] = {
        "accepted": False
    }

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_missing_acceptance_rejected(
    builder,
    tool_result
):

    del tool_result["results"][0]["acceptance"]

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_missing_article_content_rejected(
    builder,
    tool_result
):

    del tool_result["results"][0]["content"]

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_invalid_article_score_rejected(
    builder,
    tool_result
):

    tool_result["results"][0]["relevance_score"] = 2.0

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_duplicate_article_ids_rejected(
    builder,
    tool_result,
    sample_article
):

    tool_result["results"].append(
        {
            **sample_article,
            "article_id": " kb001 "
        }
    )

    tool_result["metadata"]["result_count"] = 2

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


# ==========================================
# Context Limit Tests
# ==========================================

def test_max_sources_enforced(
    tool_result,
    sample_article
):

    builder = GroundedContextBuilder(
        max_sources=1
    )

    tool_result["results"].append(
        {
            **sample_article,
            "article_id": "KB002"
        }
    )

    tool_result["metadata"]["result_count"] = 2

    context = build_context(builder, tool_result)

    assert context.source_count == 1
    assert context.sources[0].article_id == "KB001"


def test_context_budget_enforced(
    tool_result,
    sample_article
):

    tool_result["results"].append(
        {
            **sample_article,
            "article_id": "KB002"
        }
    )

    tool_result["metadata"]["result_count"] = 2

    initial_context = build_context(
        GroundedContextBuilder(),
        tool_result
    )

    first_source_size = len(
        initial_context.sources[0].model_dump_json()
    )

    builder = GroundedContextBuilder(
        max_context_chars=first_source_size
    )

    context = build_context(builder, tool_result)

    assert context.source_count == 1
    assert context.sources[0].article_id == "KB001"


def test_no_article_fits_budget(tool_result):

    builder = GroundedContextBuilder(
        max_context_chars=1
    )

    with pytest.raises(GroundingContextError):

        build_context(builder, tool_result)


def test_invalid_max_sources():

    with pytest.raises(ValueError):

        GroundedContextBuilder(max_sources=0)


def test_invalid_context_budget():

    with pytest.raises(ValueError):

        GroundedContextBuilder(
            max_context_chars=0
        )


def test_invalid_request_id(
    builder,
    tool_result
):

    with pytest.raises(GroundingContextError):

        builder.build(
            request_id=" ",
            query="VPN password reset",
            tool_result=tool_result
        )