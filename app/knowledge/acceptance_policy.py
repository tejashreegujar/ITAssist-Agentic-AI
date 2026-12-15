from dataclasses import dataclass, asdict

from app.knowledge.preprocessor import (
    ProcessedQuery,
    tokenize
)

from app.knowledge.scoring import RelevanceScore

from app.knowledge.settings import (
    AcceptanceSettings,
    DEFAULT_ACCEPTANCE_SETTINGS
)


@dataclass(frozen=True, slots=True)
class AcceptanceDecision:

    accepted: bool

    reason_code: str

    reason: str

    relevance_score: float

    meaningful_coverage: float

    meaningful_terms: tuple[str, ...]

    anchor_matches: tuple[str, ...]

    unmatched_meaningful_terms: tuple[str, ...]

    def to_dict(self) -> dict:

        result = asdict(self)

        result["meaningful_terms"] = list(
            self.meaningful_terms
        )

        result["anchor_matches"] = list(
            self.anchor_matches
        )

        result["unmatched_meaningful_terms"] = list(
            self.unmatched_meaningful_terms
        )

        return result


class RelevanceAcceptancePolicy:

    def __init__(
        self,
        settings: AcceptanceSettings | None = None
    ):

        self.settings = (
            settings or DEFAULT_ACCEPTANCE_SETTINGS
        )

    def evaluate(
        self,
        query: ProcessedQuery,
        article: dict,
        score: RelevanceScore
    ) -> AcceptanceDecision:

        query_terms = set(query.tokens)

        meaningful_terms = (
            query_terms
            - self.settings.generic_query_terms
        )

        title_terms = tokenize(
            article.get("title") or ""
        )

        category_terms = tokenize(
            article.get("category") or ""
        )

        keyword_terms = tokenize(
            " ".join(
                article.get("keywords") or []
            )
        )

        content_terms = tokenize(
            article.get("content") or ""
        )

        anchor_terms = (
            title_terms
            | category_terms
            | keyword_terms
        )

        document_terms = (
            anchor_terms
            | content_terms
        )

        matched_meaningful_terms = (
            meaningful_terms
            & document_terms
        )

        unmatched_meaningful_terms = (
            meaningful_terms
            - document_terms
        )

        anchor_matches = (
            meaningful_terms
            & anchor_terms
        )

        meaningful_coverage = (
            len(matched_meaningful_terms)
            / len(meaningful_terms)
            if meaningful_terms
            else 0.0
        )

        def create_decision(
            accepted: bool,
            reason_code: str,
            reason: str
        ) -> AcceptanceDecision:

            return AcceptanceDecision(
                accepted=accepted,
                reason_code=reason_code,
                reason=reason,
                relevance_score=score.relevance_score,
                meaningful_coverage=round(
                    meaningful_coverage, 6
                ),
                meaningful_terms=tuple(
                    sorted(meaningful_terms)
                ),
                anchor_matches=tuple(
                    sorted(anchor_matches)
                ),
                unmatched_meaningful_terms=tuple(
                    sorted(unmatched_meaningful_terms)
                )
            )

        # Rule 1: Require meaningful query terms.

        if not meaningful_terms:

            return create_decision(
                False,
                "NO_MEANINGFUL_TERMS",
                "The query contains no meaningful search terms."
            )

        # Rule 2: Reject very weak relevance scores.

        if (
            score.relevance_score
            < self.settings.minimum_relevance_score
        ):

            return create_decision(
                False,
                "LOW_RELEVANCE_SCORE",
                "The article relevance score is too low."
            )

        # Rule 3: Require evidence from article metadata.

        if (
            len(anchor_matches)
            < self.settings.minimum_anchor_matches
        ):

            return create_decision(
                False,
                "INSUFFICIENT_ANCHOR_EVIDENCE",
                "The article lacks sufficient title, "
                "category or keyword evidence."
            )

        # Rule 4: Require meaningful query coverage.

        if (
            meaningful_coverage
            < self.settings.minimum_meaningful_coverage
        ):

            return create_decision(
                False,
                "INSUFFICIENT_MEANINGFUL_COVERAGE",
                "The article does not cover enough "
                "meaningful query terms."
            )

        # All acceptance rules passed.

        return create_decision(
            True,
            "ACCEPTED",
            "The article satisfies the relevance "
            "acceptance policy."
        )

    def passes_relative_threshold(
        self,
        candidate_score: float,
        best_score: float
    ) -> bool:

        if best_score <= 0:

            return False

        required_score = (
            best_score
            * self.settings.minimum_relative_score
        )

        return candidate_score >= required_score