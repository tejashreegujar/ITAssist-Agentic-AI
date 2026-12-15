from pydantic import ValidationError

from app.knowledge.grounding_contracts import (
    KnowledgeSource,
    GroundingContext
)


class GroundingContextError(ValueError):
    """
    Raised when retrieved knowledge cannot be
    safely converted into a grounding context.
    """
    pass


class GroundedContextBuilder:

    def __init__(
        self,
        max_sources: int = 3,
        max_context_chars: int = 20000
    ):

        if (
            type(max_sources) is not int
            or not 1 <= max_sources <= 10
        ):

            raise ValueError(
                "max_sources must be between 1 and 10."
            )

        if (
            type(max_context_chars) is not int
            or max_context_chars < 1
        ):

            raise ValueError(
                "max_context_chars must be positive."
            )

        self.max_sources = max_sources
        self.max_context_chars = max_context_chars

    # ==========================================
    # Validate Retrieval Result
    # ==========================================

    @staticmethod
    def _validate_tool_result(
        tool_result: dict
    ) -> list[dict]:

        if not isinstance(tool_result, dict):

            raise GroundingContextError(
                "Invalid knowledge tool result."
            )

        if tool_result.get("tool") != "knowledge_search":

            raise GroundingContextError(
                "Only knowledge search results are allowed."
            )

        metadata = tool_result.get("metadata")

        if not isinstance(metadata, dict):

            raise GroundingContextError(
                "Knowledge retrieval metadata is missing."
            )

        if (
            metadata.get("status") != "success"
            or metadata.get("success") is not True
        ):

            raise GroundingContextError(
                "Knowledge retrieval was not successful."
            )

        articles = tool_result.get("results")

        if not isinstance(articles, list) or not articles:

            raise GroundingContextError(
                "No knowledge articles are available."
            )

        if metadata.get("result_count") != len(articles):

            raise GroundingContextError(
                "Knowledge result count is inconsistent."
            )

        return articles

    # ==========================================
    # Convert Retrieved Article
    # ==========================================

    @staticmethod
    def _build_source(
        article: dict
    ) -> KnowledgeSource:

        if not isinstance(article, dict):

            raise GroundingContextError(
                "Invalid knowledge article."
            )

        if article.get("status") != "published":

            raise GroundingContextError(
                "Only published articles are allowed."
            )

        acceptance = article.get("acceptance")

        if not isinstance(acceptance, dict):

            raise GroundingContextError(
                "Article acceptance metadata is missing."
            )

        if acceptance.get("accepted") is not True:

            raise GroundingContextError(
                "Article did not pass the acceptance policy."
            )

        try:

            return KnowledgeSource(
                article_id=article["article_id"],
                title=article["title"],
                content=article["content"],
                version=article["version"],
                source=article["source"],
                relevance_score=article["relevance_score"],
                query_coverage=article["query_coverage"]
            )

        except (KeyError, ValidationError) as exc:

            raise GroundingContextError(
                "Knowledge article metadata is invalid."
            ) from exc

    # ==========================================
    # Build Validated Grounding Context
    # ==========================================

    def build(
        self,
        request_id: str,
        query: str,
        tool_result: dict
    ) -> GroundingContext:

        articles = self._validate_tool_result(
            tool_result
        )

        validated_sources = []
        seen_article_ids = set()

        # Validate every returned article before
        # selecting sources for the context.

        for article in articles:

            source = self._build_source(article)

            if source.article_id in seen_article_ids:

                raise GroundingContextError(
                    "Duplicate knowledge article ID."
                )

            seen_article_ids.add(source.article_id)

            validated_sources.append(source)

        # Preserve retrieval ranking and apply
        # configurable context limits.

        selected_sources = []
        total_chars = 0

        for source in validated_sources:

            if len(selected_sources) >= self.max_sources:

                break

            source_chars = len(
                source.model_dump_json()
            )

            if (
                total_chars + source_chars
                > self.max_context_chars
            ):

                break

            selected_sources.append(source)

            total_chars += source_chars

        if not selected_sources:

            raise GroundingContextError(
                "No knowledge sources fit the context limit."
            )

        try:

            return GroundingContext(
                request_id=request_id,
                query=query,
                sources=selected_sources
            )

        except ValidationError as exc:

            raise GroundingContextError(
                "Unable to build a valid grounding context."
            ) from exc