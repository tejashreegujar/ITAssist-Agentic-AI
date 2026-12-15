
import logging

from time import perf_counter

from pydantic import ValidationError

from app.knowledge.contracts import (
    KnowledgeRequest,
    KnowledgeResult
)

from app.knowledge.retriever import (
    KnowledgeRetriever
)


logger = logging.getLogger(__name__)


class KnowledgeAgent:

    def __init__(
        self,
        retriever: KnowledgeRetriever
    ):

        self._retriever = retriever

    # ======================================
    # Main knowledge operation
    # ======================================

    def execute(
        self,
        request_id: str,
        query: str,
        max_results: int = 3
    ) -> KnowledgeResult:

        start_time = perf_counter()

        retrieval_method = self._retriever.method

        # ==================================
        # Step 1: Validate request
        # ==================================

        try:

            request = KnowledgeRequest(
                request_id=request_id,
                query=query,
                max_results=max_results
            )

        except ValidationError:

            return KnowledgeResult(
                request_id=(
                    request_id
                    if isinstance(request_id, str)
                    else ""
                ),

                query=(
                    query
                    if isinstance(query, str)
                    else ""
                ),

                status="invalid_request",

                message="Invalid knowledge search request.",

                retrieval_method=retrieval_method,

                error_code="KNOWLEDGE_INVALID_REQUEST",

                execution_time_ms=round(
                    (perf_counter() - start_time) * 1000,
                    2
                )
            )

        # ==================================
        # Step 2: Retrieve knowledge
        # ==================================

        try:

            articles = self._retriever.retrieve(
                query=request.query,
                max_results=request.max_results
            )

            elapsed_ms = round(
                (perf_counter() - start_time) * 1000,
                2
            )

            # ==============================
            # Step 3: Handle no matching data
            # ==============================

            if not articles:

                return KnowledgeResult(
                    request_id=request.request_id,

                    query=request.query,

                    status="no_match",

                    message=(
                        "No matching knowledge "
                        "articles were found."
                    ),

                    retrieval_method=retrieval_method,

                    execution_time_ms=elapsed_ms
                )

            # ==============================
            # Step 4: Return successful result
            # ==============================

            logger.info(
                "Knowledge retrieval completed. "
                "Request: %s, Results: %s, Duration: %s ms",

                request.request_id,

                len(articles),

                elapsed_ms
            )

            return KnowledgeResult(
                request_id=request.request_id,

                query=request.query,

                status="success",

                articles=articles,

                message="Knowledge articles retrieved.",

                retrieval_method=retrieval_method,

                execution_time_ms=elapsed_ms
            )

        # ==================================
        # Step 5: Handle retrieval failures
        # ==================================

        except Exception as exc:

            logger.error(
                "Knowledge retrieval failed. "
                "Request: %s, Error type: %s",

                request.request_id,

                type(exc).__name__
            )

            return KnowledgeResult(
                request_id=request.request_id,

                query=request.query,

                status="failed",

                message=(
                    "The knowledge service could "
                    "not complete the search."
                ),

                retrieval_method=retrieval_method,

                error_code="KNOWLEDGE_RETRIEVAL_FAILED",

                execution_time_ms=round(
                    (perf_counter() - start_time) * 1000,
                    2
                )
            )
