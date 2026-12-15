
import json

from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import ValidationError

from app.knowledge.document import KnowledgeDocument


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_KNOWLEDGE_PATH = (
    PROJECT_ROOT / "data" / "knowledge_base.json"
)


# ==========================================
# Repository exception
# ==========================================

class KnowledgeRepositoryError(RuntimeError):

    pass


# ==========================================
# Repository abstraction
# ==========================================

class KnowledgeRepository(ABC):

    @abstractmethod
    def get_all(self) -> list[KnowledgeDocument]:

        raise NotImplementedError

    @abstractmethod
    def get_published(self) -> list[KnowledgeDocument]:

        raise NotImplementedError

    @abstractmethod
    def get_by_id(
        self,
        article_id: str
    ) -> KnowledgeDocument | None:

        raise NotImplementedError


# ==========================================
# JSON repository implementation
# ==========================================

class JsonKnowledgeRepository(KnowledgeRepository):

    def __init__(
        self,
        file_path: str | Path = DEFAULT_KNOWLEDGE_PATH
    ):

        self._file_path = Path(file_path)

    # ======================================
    # Read and validate documents
    # ======================================

    def get_all(self) -> list[KnowledgeDocument]:

        try:

            with self._file_path.open(
                mode="r",
                encoding="utf-8-sig"
            ) as file:

                raw_data = json.load(file)

        except (OSError, ValueError) as exc:

            raise KnowledgeRepositoryError(
                "Unable to read the knowledge base."
            ) from exc

        if not isinstance(raw_data, list):

            raise KnowledgeRepositoryError(
                "Knowledge base must contain "
                "a JSON array."
            )

        documents = []

        article_ids = set()

        for index, raw_document in enumerate(raw_data):

            try:

                document = KnowledgeDocument.model_validate(
                    raw_document
                )

            except ValidationError as exc:

                raise KnowledgeRepositoryError(
                    f"Invalid knowledge document "
                    f"at index {index}."
                ) from exc

            if document.article_id in article_ids:

                raise KnowledgeRepositoryError(
                    f"Duplicate article ID: "
                    f"{document.article_id}"
                )

            article_ids.add(document.article_id)

            documents.append(document)

        return documents

    # ======================================
    # Return published documents only
    # ======================================

    def get_published(self) -> list[KnowledgeDocument]:

        return [
            document
            for document in self.get_all()
            if document.is_searchable
        ]

    # ======================================
    # Retrieve document by ID
    # ======================================

    def get_by_id(
        self,
        article_id: str
    ) -> KnowledgeDocument | None:

        if not isinstance(article_id, str):

            raise ValueError(
                "Article ID must be a string."
            )

        normalized_id = article_id.strip().upper()

        if not normalized_id:

            raise ValueError(
                "Article ID cannot be empty."
            )

        for document in self.get_all():

            if document.article_id == normalized_id:

                return document

        return None
