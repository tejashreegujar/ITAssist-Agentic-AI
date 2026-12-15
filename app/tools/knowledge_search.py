import logging

from app.knowledge.repository import (
    JsonKnowledgeRepository
)

from app.knowledge.preprocessor import (
    preprocess_query
)

from app.knowledge.scoring import (
    RelevanceScorer
)

from app.knowledge.settings import (
    RetrievalSettings,
    AcceptanceSettings,
    DEFAULT_RETRIEVAL_SETTINGS,
    DEFAULT_ACCEPTANCE_SETTINGS
)

from app.knowledge.acceptance_policy import (
    RelevanceAcceptancePolicy
)


logger = logging.getLogger(__name__)


def load_knowledge_base() -> list[dict]:

    repository = JsonKnowledgeRepository()

    documents = repository.get_published()

    return [
        document.model_dump(mode="json")
        for document in documents
    ]


def knowledge_search(
    query: str,
    top_k: int = 3,
    *,
    settings: RetrievalSettings | None = None,
    acceptance_settings: AcceptanceSettings | None = None
) -> list[dict]:

    settings = (
        settings or DEFAULT_RETRIEVAL_SETTINGS
    )

    acceptance_settings = (
        acceptance_settings
        or DEFAULT_ACCEPTANCE_SETTINGS
    )

    if not isinstance(query, str):

        raise ValueError(
            "Query must be a string."
        )

    if not query.strip():

        return []

    if (
        isinstance(top_k, bool)
        or not isinstance(top_k, int)
        or not 1 <= top_k <= settings.max_top_k
    ):

        raise ValueError(
            f"top_k must be between 1 "
            f"and {settings.max_top_k}."
        )

    processed_query = preprocess_query(query)

    if processed_query.is_empty:

        return []

    articles = load_knowledge_base()

    scorer = RelevanceScorer(
        settings=settings
    )

    acceptance_policy = RelevanceAcceptancePolicy(
        settings=acceptance_settings
    )

    results = []

    for article in articles:

        score = scorer.score(
            query=processed_query,
            article=article
        )

        acceptance = acceptance_policy.evaluate(
            query=processed_query,
            article=article,
            score=score
        )

        if not acceptance.accepted:

            logger.debug(
                "Knowledge article rejected. "
                "Article ID: %s | Reason: %s",
                article.get("article_id"),
                acceptance.reason_code
            )

            continue

        results.append({

            "article_id": article["article_id"],

            "title": article["title"],

            "category": article["category"],

            "content": article["content"],

            "score": score.relevance_score,

            "relevance_score": score.relevance_score,

            "query_coverage": score.query_coverage,

            "matched_terms": list(
                score.matched_terms
            ),

            "unmatched_terms": list(
                score.unmatched_terms
            ),

            "score_breakdown": score.to_dict(),

            "query_tokens": list(
                processed_query.tokens
            ),

            "acceptance": acceptance.to_dict(),

            "version": article["version"],

            "source": article["source"],

            "status": article["status"],

            "updated_at": article["updated_at"]
        })

    # Deterministic article ranking.

    results.sort(
        key=lambda article: (
            -article["relevance_score"],
            -article["query_coverage"],
            article["article_id"]
        )
    )

    if not results:

        return []

    # Remove weak secondary results.

    best_score = results[0]["relevance_score"]

    filtered_results = []

    for article in results:

        if acceptance_policy.passes_relative_threshold(
            candidate_score=article["relevance_score"],
            best_score=best_score
        ):

            filtered_results.append(article)

        else:

            logger.debug(
                "Secondary article rejected. "
                "Article ID: %s | Reason: %s",
                article["article_id"],
                "LOW_RELATIVE_SCORE"
            )

    return filtered_results[:top_k]