import logging

from time import perf_counter
from typing import Callable, Any

from app.llm.model_factory import (
    get_structured_model
)

from app.knowledge.grounding_contracts import (
    GroundingContext,
    GeneratedKnowledgeAnswer,
    KnowledgeCitation,
    GroundedResponse
)

from app.knowledge.grounding_prompts import (
    GroundingPromptBuilder
)

from app.knowledge.citation_validator import (
    CitationValidator
)


logger = logging.getLogger(__name__)


INSUFFICIENT_EVIDENCE_MESSAGE = (
    "The available IT support knowledge does not "
    "contain enough information to fully answer "
    "your question.\n\n"
    "Please provide more details or contact IT support."
)


INVALID_CITATION_MESSAGE = (
    "I could not verify the knowledge sources "
    "supporting the generated answer.\n\n"
    "Please try rephrasing your question or "
    "contact IT support."
)


GENERATION_FAILURE_MESSAGE = (
    "I could not generate a verified IT support "
    "response at this time.\n\n"
    "Please try again later or contact IT support."
)


class GroundedResponseService:

    def __init__(
        self,
        model_factory: Callable[..., Any] | None = None,
        prompt_builder: GroundingPromptBuilder | None = None,
        citation_validator: CitationValidator | None = None
    ):

        self._model_factory = (
            model_factory
            if model_factory is not None
            else get_structured_model
        )

        self._prompt_builder = (
            prompt_builder
            if prompt_builder is not None
            else GroundingPromptBuilder()
        )

        self._citation_validator = (
            citation_validator
            if citation_validator is not None
            else CitationValidator()
        )

    # ==========================================
    # Safe Failure Response
    # ==========================================

    @staticmethod
    def _failure(
        request_id: str,
        error_code: str
    ) -> GroundedResponse:

        return GroundedResponse(
            request_id=request_id,
            answer=GENERATION_FAILURE_MESSAGE,
            status="generation_failed",
            citations=[],
            citation_validated=False,
            error_code=error_code
        )

    # ==========================================
    # Insufficient Evidence Response
    # ==========================================

    @staticmethod
    def _insufficient_evidence(
        request_id: str
    ) -> GroundedResponse:

        return GroundedResponse(
            request_id=request_id,
            answer=INSUFFICIENT_EVIDENCE_MESSAGE,
            status="insufficient_evidence",
            citations=[],
            citation_validated=False,
            error_code=None
        )

    # ==========================================
    # Invalid Citation Response
    # ==========================================

    @staticmethod
    def _invalid_citations(
        request_id: str
    ) -> GroundedResponse:

        return GroundedResponse(
            request_id=request_id,
            answer=INVALID_CITATION_MESSAGE,
            status="invalid_citations",
            citations=[],
            citation_validated=False,
            error_code="KNOWLEDGE_INVALID_CITATIONS"
        )

    # ==========================================
    # Structured Output Validation
    # ==========================================

    @staticmethod
    def _validate_generated_answer(
        raw_response: Any
    ) -> GeneratedKnowledgeAnswer:

        if isinstance(
            raw_response,
            GeneratedKnowledgeAnswer
        ):

            return GeneratedKnowledgeAnswer.model_validate(
                raw_response.model_dump()
            )

        if isinstance(raw_response, dict):

            return GeneratedKnowledgeAnswer.model_validate(
                raw_response
            )

        raise ValueError(
            "Unexpected structured response type."
        )

    # ==========================================
    # Main Grounded Response Generation
    # ==========================================

    def generate(
        self,
        context: GroundingContext
    ) -> GroundedResponse:

        started_at = perf_counter()

        request_id = "UNKNOWN"

        try:

            # Step 1: Validate grounding context.

            if not isinstance(
                context,
                GroundingContext
            ):

                return self._failure(
                    request_id=request_id,
                    error_code="GROUNDING_INVALID_CONTEXT"
                )

            try:

                context = GroundingContext.model_validate(
                    context.model_dump()
                )

            except ValueError:

                return self._failure(
                    request_id=request_id,
                    error_code="GROUNDING_INVALID_CONTEXT"
                )

            request_id = context.request_id

            logger.info(
                "Grounded response started. "
                "request_id=%s source_count=%s",
                request_id,
                context.source_count
            )

            from app.security.ai_policy import blocked_data, record_rejection
            if any(blocked_data(source.model_dump()) for source in context.sources):
                record_rejection("rag_source")
                return self._failure(request_id, "AI_SECURITY_UNTRUSTED_SOURCE")

            # Step 2: Build grounding messages.

            messages = self._prompt_builder.build_messages(
                context
            )

            # Step 3: Obtain structured LLM.

            model = self._model_factory(
                GeneratedKnowledgeAnswer
            )

            # Step 4: Execute LLM.

            raw_response = model.invoke(messages)

            # Step 5: Validate structured response.

            try:

                generated = self._validate_generated_answer(
                    raw_response
                )

            except (ValueError, TypeError):

                logger.warning(
                    "Invalid structured knowledge response. "
                    "request_id=%s",
                    request_id
                )

                return self._failure(
                    request_id=request_id,
                    error_code=(
                        "GROUNDING_INVALID_STRUCTURED_OUTPUT"
                    )
                )

            if blocked_data(generated.model_dump()):
                record_rejection("grounded_output")
                return self._failure(request_id, "AI_SECURITY_UNSAFE_OUTPUT")

            # Step 6: Handle insufficient evidence.

            if generated.insufficient_evidence:

                logger.info(
                    "Insufficient knowledge evidence. "
                    "request_id=%s",
                    request_id
                )

                return self._insufficient_evidence(
                    request_id
                )

            # Step 7: Validate generated citations.

            validation = self._citation_validator.validate(
                context=context,
                citation_ids=generated.cited_article_ids
            )

            if not validation.valid:

                logger.warning(
                    "Knowledge citation validation failed. "
                    "request_id=%s reason_code=%s",
                    request_id,
                    validation.reason_code
                )

                return self._invalid_citations(
                    request_id
                )

            # Step 8: Resolve trusted relevance metadata.

            source_map = {
                source.article_id: source
                for source in context.sources
            }

            citations = []

            for citation in validation.citations:

                trusted_source = source_map[
                    citation.article_id
                ]

                citations.append(
                    KnowledgeCitation(
                        article_id=citation.article_id,
                        title=citation.title,
                        version=citation.version,
                        source=citation.source,
                        relevance_score=(
                            trusted_source.relevance_score
                        )
                    )
                )

            # Step 9: Construct final response.

            result = GroundedResponse(
                request_id=request_id,
                answer=generated.answer,
                status="success",
                citations=citations,
                citation_validated=True,
                error_code=None
            )

            logger.info(
                "Grounded response completed. "
                "request_id=%s citation_count=%s",
                request_id,
                result.citation_count
            )

            return result

        except Exception as exc:

            status_code = getattr(exc, "status_code", None)

            if status_code is None:
                status_code = getattr(exc, "code", None)

            if isinstance(status_code, int):
                safe_status_code = status_code
            elif (
                isinstance(status_code, str)
                and status_code.isdigit()
                and len(status_code) == 3
            ):
                safe_status_code = int(status_code)
            else:
                safe_status_code = "UNKNOWN"

            logger.error(
                "Grounded response generation failed. "
                "request_id=%s "
                "exception_type=%s "
                "provider_status_code=%s",
                request_id,
                type(exc).__name__,
                safe_status_code
            )

            return self._failure(
                request_id=request_id,
                error_code="GROUNDING_GENERATION_FAILED"
            )

        finally:

            execution_time_ms = (
                perf_counter() - started_at
            ) * 1000

            logger.info(
                "Grounded response execution finished. "
                "request_id=%s execution_time_ms=%.2f",
                request_id,
                execution_time_ms
            )
