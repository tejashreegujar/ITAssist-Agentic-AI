from abc import ABC, abstractmethod
from typing import Any, Callable

from app.tools.knowledge_search import knowledge_search
from app.knowledge.query_scope import requires_clarification


# ==========================================
# Retrieval interface
# ==========================================

class KnowledgeRetriever(ABC):

    @property
    @abstractmethod
    def method(self) -> str:

        raise NotImplementedError

    @abstractmethod
    def retrieve(
        self,
        query: str,
        max_results: int = 3
    ) -> list[dict[str, Any]]:

        raise NotImplementedError


# ==========================================
# Existing keyword retrieval adapter
# ==========================================

class KeywordKnowledgeRetriever(KnowledgeRetriever):

    def __init__(
        self,
        search_function: Callable | None = None
    ):

        self._search_function = (
            search_function
            if search_function is not None
            else knowledge_search
        )

    @property
    def method(self) -> str:

        return "keyword"

    def retrieve(
        self,
        query: str,
        max_results: int = 3
    ) -> list[dict[str, Any]]:

        if not isinstance(query, str) or not query.strip():

            raise ValueError(
                "Knowledge query cannot be empty."
            )

        if not 1 <= max_results <= 10:

            raise ValueError(
                "Invalid maximum result count."
            )

        if requires_clarification(query):
            return []

        results = self._search_function(
            query.strip()
        )

        if not isinstance(results, list):

            raise TypeError(
                "Knowledge retrieval must return a list."
            )

        if any(
            not isinstance(article, dict)
            for article in results
        ):

            raise TypeError(
                "Knowledge articles must be dictionaries."
            )

        return results[:max_results]
