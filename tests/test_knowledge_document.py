
import pytest

from pydantic import ValidationError

from app.knowledge.document import (
    KnowledgeDocument,
    DocumentStatus
)


@pytest.fixture
def valid_document():
    return {
        "article_id": "KB001",
        "title": "VPN Password Reset",
        "category": "VPN",
        "content": "Reset your VPN password.",
        "keywords": ["vpn", "password"],
        "source": "knowledge_base.json",
        "status": "published",
        "version": 1
    }


def test_valid_document(valid_document):
    document = KnowledgeDocument(**valid_document)

    assert document.article_id == "KB001"
    assert document.is_searchable is True


def test_article_id_normalization(valid_document):
    valid_document["article_id"] = " kb001 "

    document = KnowledgeDocument(**valid_document)

    assert document.article_id == "KB001"


def test_invalid_article_id(valid_document):
    valid_document["article_id"] = "KB 001"

    with pytest.raises(ValidationError):
        KnowledgeDocument(**valid_document)


def test_missing_title(valid_document):
    del valid_document["title"]

    with pytest.raises(ValidationError):
        KnowledgeDocument(**valid_document)


def test_blank_content(valid_document):
    valid_document["content"] = "   "

    with pytest.raises(ValidationError):
        KnowledgeDocument(**valid_document)


def test_invalid_version(valid_document):
    valid_document["version"] = 0

    with pytest.raises(ValidationError):
        KnowledgeDocument(**valid_document)


def test_keyword_normalization(valid_document):
    valid_document["keywords"] = [
        "VPN",
        " vpn ",
        "PASSWORD",
        "",
        "password"
    ]

    document = KnowledgeDocument(**valid_document)

    assert document.keywords == ["vpn", "password"]


def test_default_document_status(valid_document):
    del valid_document["status"]

    document = KnowledgeDocument(**valid_document)

    assert document.status == DocumentStatus.DRAFT
    assert document.is_searchable is False


def test_archived_document_not_searchable(valid_document):
    valid_document["status"] = "archived"

    document = KnowledgeDocument(**valid_document)

    assert document.is_searchable is False


def test_invalid_document_status(valid_document):
    valid_document["status"] = "unknown"

    with pytest.raises(ValidationError):
        KnowledgeDocument(**valid_document)


def test_invalid_timestamp_order(valid_document):
    valid_document["created_at"] = "2026-12-09T10:00:00Z"
    valid_document["updated_at"] = "2026-12-08T10:00:00Z"

    with pytest.raises(ValidationError):
        KnowledgeDocument(**valid_document)


def test_source_reference(valid_document):
    valid_document["version"] = 2

    document = KnowledgeDocument(**valid_document)

    assert document.source_reference == "KB001 (version 2)"
