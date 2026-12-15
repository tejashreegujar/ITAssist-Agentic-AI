import logging

from time import perf_counter

from langchain_core.messages import AIMessage

from app.graph.state import (
    ITAssistState,
    empty_grounding_state
)

from app.knowledge.context_builder import (
    GroundedContextBuilder,
    GroundingContextError
)

from app.knowledge.grounding_contracts import (
    GroundedResponse
)

from app.knowledge.grounded_response import (
    GroundedResponseService,
    GENERATION_FAILURE_MESSAGE,
    INVALID_CITATION_MESSAGE,
    INSUFFICIENT_EVIDENCE_MESSAGE
)

from app.knowledge.fallback import (
    KnowledgeFallbackService
)


logger = logging.getLogger(__name__)


class KnowledgeResponseHandler:
    """
    Enterprise knowledge response orchestration.

    Responsibilities:
    - Validate knowledge retrieval results.
    - Build grounded knowledge context.
    - Generate structured responses.
    - Validate citation authorization.
    - Prevent cross-request contamination.
    - Return deterministic fallback responses.
    - Capture execution metrics.
    """

    def __init__(
        self,
        context_builder=None,
        response_service=None
    ):

        self._context_builder = (
            context_builder
            if context_builder is not None
            else GroundedContextBuilder()
        )

        self._response_service = (
            response_service
            if response_service is not None
            else GroundedResponseService()
        )

    # ==========================================
    # Build enterprise state update
    # ==========================================

    @staticmethod
    def _build_update(
        answer: str,
        status: str,
        started_at: float,
        citations: list[dict] | None = None,
        citation_validated: bool = False,
        error: str | None = None,
        error_code: str | None = None
    ) -> dict:

        citations = citations or []

        execution_time_ms = (
            perf_counter() - started_at
        ) * 1000

        return {
            **empty_grounding_state(),

            "final_response": answer,

            "messages": [
                AIMessage(content=answer)
            ],

            "grounded_response_status": status,

            "knowledge_citations": citations,

            "citation_validated": citation_validated,

            "citation_count": len(citations),

            "grounded_response_time_ms": round(
                execution_time_ms,
                2
            ),

            "grounding_error_code": error_code,

            "error": error,

            "error_code": error_code
        }

    # ==========================================
    # Safe failure response
    # ==========================================

    def _failure(
        self,
        started_at: float,
        error: str,
        error_code: str
    ) -> dict:

        return self._build_update(
            answer=GENERATION_FAILURE_MESSAGE,
            status="generation_failed",
            started_at=started_at,
            error=error,
            error_code=error_code
        )

    # ==========================================
    # Execute knowledge response
    # ==========================================

    def execute(
        self,
        state: ITAssistState
    ) -> dict:

        started_at = perf_counter()

        request_id = state.get("request_id") or ""

        try:

            # ==================================
            # Validate retrieval result
            # ==================================

            tool_result = state.get("tool_result")

            if (
                not isinstance(tool_result, dict)
                or tool_result.get("tool")
                != "knowledge_search"
            ):

                return self._failure(
                    started_at=started_at,
                    error="Invalid knowledge tool result.",
                    error_code=(
                        "GROUNDING_INVALID_TOOL_RESULT"
                    )
                )

            metadata = tool_result.get("metadata")

            if not isinstance(metadata, dict):

                return self._failure(
                    started_at=started_at,
                    error="Knowledge metadata is missing.",
                    error_code=(
                        "GROUNDING_INVALID_METADATA"
                    )
                )

            retrieval_status = metadata.get("status")

            # ==================================
            # Retrieval failure
            # ==================================

            if retrieval_status == "failed":

                return self._build_update(
                    answer=(
                        KnowledgeFallbackService
                        .retrieval_failed()
                    ),
                    status="retrieval_failed",
                    started_at=started_at,
                    error=(
                        state.get("error")
                        or "Knowledge retrieval failed."
                    ),
                    error_code=(
                        state.get("error_code")
                        or "KNOWLEDGE_RETRIEVAL_FAILED"
                    )
                )

            # ==================================
            # Preserve existing request errors
            # ==================================

            if state.get("error"):

                return self._failure(
                    started_at=started_at,
                    error=state["error"],
                    error_code=(
                        state.get("error_code")
                        or "GROUNDING_REQUEST_FAILED"
                    )
                )

            # ==================================
            # No matching knowledge
            # No response LLM call required
            # ==================================

            if retrieval_status == "no_match":

                if (
                    metadata.get("success") is not True
                    or tool_result.get("results") != []
                    or metadata.get("result_count") != 0
                ):

                    return self._failure(
                        started_at=started_at,
                        error=(
                            "Inconsistent retrieval metadata."
                        ),
                        error_code=(
                            "GROUNDING_INVALID_METADATA"
                        )
                    )

                return self._build_update(
                    answer=(
                        KnowledgeFallbackService
                        .no_match()
                    ),
                    status="no_match",
                    started_at=started_at
                )

            # ==================================
            # Validate retrieval status
            # ==================================

            if retrieval_status != "success":

                return self._failure(
                    started_at=started_at,
                    error="Unexpected retrieval status.",
                    error_code=(
                        "GROUNDING_INVALID_RETRIEVAL_STATUS"
                    )
                )

            # ==================================
            # Build grounded knowledge context
            # ==================================

            context = self._context_builder.build(
                request_id=request_id,
                query=state.get("query") or "",
                tool_result=tool_result
            )

            # ==================================
            # Generate grounded response
            # ==================================

            raw_result = (
                self._response_service.generate(context)
            )

            # Revalidate the response contract
            # before accepting it into graph state.

            result = GroundedResponse.model_validate(
                raw_result.model_dump()
            )

            # ==================================
            # Request isolation guard
            # ==================================

            if result.request_id != request_id:

                return self._failure(
                    started_at=started_at,
                    error="Grounded response request mismatch.",
                    error_code=(
                        "GROUNDING_REQUEST_MISMATCH"
                    )
                )

            # ==================================
            # Successful grounded response
            # ==================================

            if result.status == "success":

                source_map = {
                    source.article_id: source
                    for source in context.sources
                }

                citations = []

                seen_ids = set()

                for citation in result.citations:

                    article_id = citation.article_id

                    # Reject unauthorized citations.

                    if article_id not in source_map:

                        return self._build_update(
                            answer=INVALID_CITATION_MESSAGE,
                            status="invalid_citations",
                            started_at=started_at,
                            error="Unauthorized citation.",
                            error_code=(
                                "KNOWLEDGE_INVALID_CITATIONS"
                            )
                        )

                    # Prevent duplicate citations.

                    if article_id in seen_ids:
                        continue

                    seen_ids.add(article_id)

                    source = source_map[article_id]

                    # Reconstruct metadata from
                    # trusted knowledge context.

                    citations.append({
                        "article_id": source.article_id,
                        "title": source.title,
                        "version": source.version,
                        "source": source.source,
                        "relevance_score": (
                            source.relevance_score
                        )
                    })

                logger.info(
                    "Grounded response completed. "
                    "request_id=%s citation_count=%s",
                    request_id,
                    len(citations)
                )

                return self._build_update(
                    answer=result.answer,
                    status="success",
                    started_at=started_at,
                    citations=citations,
                    citation_validated=True
                )

            # ==================================
            # Insufficient evidence
            # ==================================

            if result.status == "insufficient_evidence":

                return self._build_update(
                    answer=INSUFFICIENT_EVIDENCE_MESSAGE,
                    status="insufficient_evidence",
                    started_at=started_at
                )

            # ==================================
            # Invalid citations
            # ==================================

            if result.status == "invalid_citations":

                return self._build_update(
                    answer=INVALID_CITATION_MESSAGE,
                    status="invalid_citations",
                    started_at=started_at,
                    error="Knowledge citation validation failed.",
                    error_code=(
                        result.error_code
                        or "KNOWLEDGE_INVALID_CITATIONS"
                    )
                )

            # ==================================
            # Generation failure
            # ==================================

            return self._failure(
                started_at=started_at,
                error="Grounded response generation failed.",
                error_code=(
                    result.error_code
                    or "GROUNDING_GENERATION_FAILED"
                )
            )

        except GroundingContextError:

            logger.warning(
                "Grounding context rejected. request_id=%s",
                request_id
            )

            return self._failure(
                started_at=started_at,
                error="Grounding context validation failed.",
                error_code="GROUNDING_INVALID_CONTEXT"
            )

        except Exception as exc:

            logger.error(
                "Knowledge response handler failed. "
                "request_id=%s exception_type=%s",
                request_id,
                type(exc).__name__
            )

            return self._failure(
                started_at=started_at,
                error="Knowledge response processing failed.",
                error_code="KNOWLEDGE_RESPONSE_FAILED"
            )