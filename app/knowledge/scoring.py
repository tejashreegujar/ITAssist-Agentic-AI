
from dataclasses import dataclass, asdict

from app.knowledge.preprocessor import (
    ProcessedQuery,
    tokenize
)

from app.knowledge.settings import (
    RetrievalSettings,
    DEFAULT_RETRIEVAL_SETTINGS
)


@dataclass(frozen=True, slots=True)
class RelevanceScore:

    title_match: float

    category_match: float

    keyword_match: float

    content_match: float

    weighted_field_score: float

    query_coverage: float

    relevance_score: float

    matched_terms: tuple[str, ...]

    unmatched_terms: tuple[str, ...]

    def to_dict(self) -> dict:

        result = asdict(self)

        result["matched_terms"] = list(
            self.matched_terms
        )

        result["unmatched_terms"] = list(
            self.unmatched_terms
        )

        return result


class RelevanceScorer:

    def __init__(
        self,
        settings: RetrievalSettings | None = None
    ):

        self.settings = (
            settings
            or DEFAULT_RETRIEVAL_SETTINGS
        )

    @staticmethod
    def calculate_match_ratio(
        query_tokens: set[str],
        field_tokens: set[str]
    ) -> float:

        if not query_tokens:

            return 0.0

        matched = (
            query_tokens & field_tokens
        )

        return (
            len(matched)
            / len(query_tokens)
        )

    def score(
        self,
        query: ProcessedQuery,
        article: dict
    ) -> RelevanceScore:

        query_tokens = set(query.tokens)

        title_tokens = tokenize(
            article.get("title", "")
        )

        category_tokens = tokenize(
            article.get("category", "")
        )

        keyword_tokens = tokenize(
            " ".join(
                article.get("keywords", [])
            )
        )

        content_tokens = tokenize(
            article.get("content", "")
        )

        title_match = self.calculate_match_ratio(
            query_tokens,
            title_tokens
        )

        category_match = self.calculate_match_ratio(
            query_tokens,
            category_tokens
        )

        keyword_match = self.calculate_match_ratio(
            query_tokens,
            keyword_tokens
        )

        content_match = self.calculate_match_ratio(
            query_tokens,
            content_tokens
        )

        weighted_field_score = (

            title_match
            * self.settings.title_weight

            + category_match
            * self.settings.category_weight

            + keyword_match
            * self.settings.keyword_weight

            + content_match
            * self.settings.content_weight

        )

        all_document_tokens = (

            title_tokens
            | category_tokens
            | keyword_tokens
            | content_tokens

        )

        matched_terms = (
            query_tokens & all_document_tokens
        )

        unmatched_terms = (
            query_tokens - all_document_tokens
        )

        query_coverage = (

            len(matched_terms) / len(query_tokens)

            if query_tokens

            else 0.0

        )

        relevance_score = (

            weighted_field_score
            * self.settings.field_match_weight

            + query_coverage
            * self.settings.coverage_weight

        )

        relevance_score = max(
            0.0,
            min(1.0, relevance_score)
        )

        return RelevanceScore(

            title_match=round(title_match, 6),

            category_match=round(
                category_match, 6
            ),

            keyword_match=round(
                keyword_match, 6
            ),

            content_match=round(
                content_match, 6
            ),

            weighted_field_score=round(
                weighted_field_score, 6
            ),

            query_coverage=round(
                query_coverage, 6
            ),

            relevance_score=round(
                relevance_score, 6
            ),

            matched_terms=tuple(
                sorted(matched_terms)
            ),

            unmatched_terms=tuple(
                sorted(unmatched_terms)
            )
        )
