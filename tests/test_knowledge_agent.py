
import pytest

from app.agents.knowledge_agent import KnowledgeAgent

from app.knowledge.retriever import (
    KeywordKnowledgeRetriever
)


@pytest.fixture
def sample_articles():

    return [
        {
            "article_id": "KB001",
            "title": "VPN Password Reset",
            "content": "Reset your VPN password."
        },
        {
            "article_id": "KB002",
            "title": "Laptop Troubleshooting",
            "content": "Restart your laptop."
        },
        {
            "article_id": "KB003",
            "title": "Email Access Issues",
            "content": "Verify your email settings."
        }
    ]


# Test 1: Successful retrieval

def test_successful_knowledge_retrieval(sample_articles):

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: sample_articles
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-001",
        query="VPN password"
    )

    assert result.success is True

    assert result.status == "success"

    assert result.result_count == 3

    assert result.articles[0]["article_id"] == "KB001"


# Test 2: No matching articles

def test_no_matching_articles():

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: []
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-002",
        query="Unknown IT issue"
    )

    assert result.success is True

    assert result.status == "no_match"

    assert result.result_count == 0

    assert result.error_code is None


# Test 3: Empty query

def test_empty_query():

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: pytest.fail(
            "Retrieval should not be executed."
        )
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-003",
        query=""
    )

    assert result.success is False

    assert result.status == "invalid_request"

    assert result.error_code == "KNOWLEDGE_INVALID_REQUEST"


# Test 4: Whitespace query

def test_whitespace_query():

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: pytest.fail(
            "Retrieval should not be executed."
        )
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-004",
        query="    "
    )

    assert result.status == "invalid_request"


# Test 5: Missing request ID

def test_missing_request_id():

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: pytest.fail(
            "Retrieval should not be executed."
        )
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="",
        query="VPN issue"
    )

    assert result.status == "invalid_request"


# Test 6: Maximum result limit

def test_maximum_result_limit(sample_articles):

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: sample_articles
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-006",
        query="IT issues",
        max_results=2
    )

    assert result.status == "success"

    assert result.result_count == 2


# Test 7: Invalid result limit

def test_invalid_result_limit():

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: pytest.fail(
            "Retrieval should not be executed."
        )
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-007",
        query="VPN issue",
        max_results=0
    )

    assert result.status == "invalid_request"


# Test 8: Retrieval failure

def test_retrieval_failure():

    def failing_search(query):

        raise RuntimeError(
            "Simulated knowledge service failure"
        )

    retriever = KeywordKnowledgeRetriever(
        search_function=failing_search
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-008",
        query="VPN issue"
    )

    assert result.success is False

    assert result.status == "failed"

    assert result.error_code == "KNOWLEDGE_RETRIEVAL_FAILED"

    assert result.articles == []


# Test 9: Invalid retrieval response

def test_invalid_retrieval_response():

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: None
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-009",
        query="VPN issue"
    )

    assert result.status == "failed"

    assert result.error_code == "KNOWLEDGE_RETRIEVAL_FAILED"


# Test 10: Retrieval metadata

def test_retrieval_metadata(sample_articles):

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: sample_articles
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-010",
        query="VPN issue"
    )

    assert result.request_id == "REQ-010"

    assert result.retrieval_method == "keyword"

    assert result.execution_time_ms >= 0


# Test 11: Query normalization

def test_query_normalization(sample_articles):

    received_queries = []

    def capture_search(query):

        received_queries.append(query)

        return sample_articles

    retriever = KeywordKnowledgeRetriever(
        search_function=capture_search
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-011",
        query="   VPN password reset   "
    )

    assert result.status == "success"

    assert received_queries == [
        "VPN password reset"
    ]


# Test 12: Invalid article format

def test_invalid_article_format():

    retriever = KeywordKnowledgeRetriever(
        search_function=lambda query: [
            "Invalid article"
        ]
    )

    agent = KnowledgeAgent(retriever)

    result = agent.execute(
        request_id="REQ-012",
        query="VPN issue"
    )

    assert result.status == "failed"

    assert result.error_code == "KNOWLEDGE_RETRIEVAL_FAILED"
