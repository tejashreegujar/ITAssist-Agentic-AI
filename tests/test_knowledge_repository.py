
import json
import importlib

import pytest

from app.knowledge.repository import (
    JsonKnowledgeRepository,
    KnowledgeRepositoryError
)


@pytest.fixture
def sample_documents():
    return [
        {
            "article_id": "KB001",
            "title": "VPN Password Reset",
            "category": "VPN",
            "content": "Reset VPN password.",
            "source": "test",
            "status": "published"
        },
        {
            "article_id": "KB002",
            "title": "Laptop Troubleshooting",
            "category": "Hardware",
            "content": "Restart laptop.",
            "source": "test",
            "status": "draft"
        },
        {
            "article_id": "KB003",
            "title": "Legacy Email Settings",
            "category": "Email",
            "content": "Old email configuration.",
            "source": "test",
            "status": "archived"
        }
    ]


def create_repository(tmp_path, documents):
    file_path = tmp_path / "knowledge_base.json"

    file_path.write_text(
        json.dumps(documents),
        encoding="utf-8"
    )

    return JsonKnowledgeRepository(file_path)


def test_get_all_documents(tmp_path, sample_documents):
    repository = create_repository(
        tmp_path,
        sample_documents
    )

    assert len(repository.get_all()) == 3


def test_get_published_documents(tmp_path, sample_documents):
    repository = create_repository(
        tmp_path,
        sample_documents
    )

    documents = repository.get_published()

    assert len(documents) == 1
    assert documents[0].article_id == "KB001"


def test_get_document_by_id(tmp_path, sample_documents):
    repository = create_repository(
        tmp_path,
        sample_documents
    )

    document = repository.get_by_id(" kb001 ")

    assert document is not None
    assert document.article_id == "KB001"


def test_document_not_found(tmp_path, sample_documents):
    repository = create_repository(
        tmp_path,
        sample_documents
    )

    assert repository.get_by_id("KB999") is None


def test_duplicate_article_ids(tmp_path, sample_documents):
    duplicate = dict(sample_documents[0])
    duplicate["article_id"] = "kb001"

    sample_documents.append(duplicate)

    repository = create_repository(
        tmp_path,
        sample_documents
    )

    with pytest.raises(
        KnowledgeRepositoryError,
        match="Duplicate article ID"
    ):
        repository.get_all()


def test_missing_knowledge_file(tmp_path):
    repository = JsonKnowledgeRepository(
        tmp_path / "missing.json"
    )

    with pytest.raises(KnowledgeRepositoryError):
        repository.get_all()


def test_invalid_json(tmp_path):
    file_path = tmp_path / "knowledge_base.json"

    file_path.write_text(
        "{ invalid json",
        encoding="utf-8"
    )

    repository = JsonKnowledgeRepository(file_path)

    with pytest.raises(KnowledgeRepositoryError):
        repository.get_all()


def test_invalid_document(tmp_path, sample_documents):
    del sample_documents[0]["title"]

    repository = create_repository(
        tmp_path,
        sample_documents
    )

    with pytest.raises(
        KnowledgeRepositoryError,
        match="Invalid knowledge document"
    ):
        repository.get_all()


def test_invalid_root_structure(tmp_path):
    repository = create_repository(
        tmp_path,
        {"articles": []}
    )

    with pytest.raises(KnowledgeRepositoryError):
        repository.get_all()


def test_empty_knowledge_base(tmp_path):
    repository = create_repository(tmp_path, [])

    assert repository.get_all() == []
    assert repository.get_published() == []


def test_search_excludes_unpublished_documents(
    tmp_path,
    monkeypatch
):
    search_module = importlib.import_module(
        "app.tools.knowledge_search"
    )

    documents = [
        {
            "article_id": "KB101",
            "title": "Zebratest Published",
            "category": "Test",
            "content": "Zebratest published instructions.",
            "keywords": ["zebratest"],
            "source": "test",
            "status": "published"
        },
        {
            "article_id": "KB102",
            "title": "Zebratest Draft",
            "category": "Test",
            "content": "Zebratest draft instructions.",
            "keywords": ["zebratest"],
            "source": "test",
            "status": "draft"
        },
        {
            "article_id": "KB103",
            "title": "Zebratest Archived",
            "category": "Test",
            "content": "Zebratest archived instructions.",
            "keywords": ["zebratest"],
            "source": "test",
            "status": "archived"
        }
    ]

    repository = create_repository(
        tmp_path,
        documents
    )

    monkeypatch.setattr(
        search_module,
        "JsonKnowledgeRepository",
        lambda: repository
    )

    results = search_module.knowledge_search(
        "zebratest"
    )

    returned_ids = {
        article["article_id"]
        for article in results
    }

    assert returned_ids == {"KB101"}
