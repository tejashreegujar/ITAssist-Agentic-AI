import re

from dataclasses import dataclass, asdict

from app.knowledge.grounding_contracts import (
    GroundingContext
)


ARTICLE_ID_PATTERN = re.compile(
    r"^[A-Z0-9][A-Z0-9_-]{0,49}$"
)


@dataclass(frozen=True, slots=True)
class ResolvedCitation:

    article_id: str
    title: str
    version: int
    source: str

    @property
    def reference(self) -> str:

        return (
            f"{self.article_id} "
            f"(version {self.version})"
        )

    def to_dict(self) -> dict:

        return {
            **asdict(self),
            "reference": self.reference
        }


@dataclass(frozen=True, slots=True)
class CitationValidationResult:

    request_id: str
    valid: bool
    reason_code: str
    message: str

    citations: tuple[ResolvedCitation, ...] = ()
    invalid_article_ids: tuple[str, ...] = ()
    duplicate_count: int = 0

    @property
    def citation_count(self) -> int:

        return len(self.citations)

    @property
    def citation_ids(self) -> tuple[str, ...]:

        return tuple(
            citation.article_id
            for citation in self.citations
        )

    def to_dict(self) -> dict:

        return {
            "request_id": self.request_id,
            "valid": self.valid,
            "reason_code": self.reason_code,
            "message": self.message,
            "citation_count": self.citation_count,
            "citation_ids": list(self.citation_ids),
            "citations": [
                citation.to_dict()
                for citation in self.citations
            ],
            "invalid_article_ids": list(
                self.invalid_article_ids
            ),
            "duplicate_count": self.duplicate_count
        }


class CitationValidator:

    MAX_CITATIONS = 20

    # ==========================================
    # Normalize Article ID
    # ==========================================

    @staticmethod
    def normalize_article_id(
        article_id: str
    ) -> str:

        if not isinstance(article_id, str):

            raise ValueError(
                "Citation ID must be a string."
            )

        normalized = article_id.strip().upper()

        if not ARTICLE_ID_PATTERN.fullmatch(
            normalized
        ):

            raise ValueError(
                "Invalid citation ID format."
            )

        return normalized

    # ==========================================
    # Create Rejection Result
    # ==========================================

    @staticmethod
    def _reject(
        request_id: str,
        reason_code: str,
        message: str,
        invalid_article_ids: tuple[str, ...] = (),
        duplicate_count: int = 0
    ) -> CitationValidationResult:

        return CitationValidationResult(
            request_id=request_id,
            valid=False,
            reason_code=reason_code,
            message=message,
            invalid_article_ids=invalid_article_ids,
            duplicate_count=duplicate_count
        )

    # ==========================================
    # Validate Citations
    # ==========================================

    def validate(
        self,
        context: GroundingContext,
        citation_ids: list[str] | tuple[str, ...]
    ) -> CitationValidationResult:

        if not isinstance(context, GroundingContext):

            return self._reject(
                request_id="",
                reason_code="INVALID_CONTEXT",
                message="A valid grounding context is required."
            )

        # Revalidate context before trusting its sources.

        try:

            context = GroundingContext.model_validate(
                context.model_dump()
            )

        except ValueError:

            return self._reject(
                request_id="",
                reason_code="INVALID_CONTEXT",
                message="Grounding context validation failed."
            )

        request_id = context.request_id

        if not isinstance(
            citation_ids,
            (list, tuple)
        ):

            return self._reject(
                request_id=request_id,
                reason_code="INVALID_CITATION_FORMAT",
                message="Citations must be a list or tuple."
            )

        if not citation_ids:

            return self._reject(
                request_id=request_id,
                reason_code="MISSING_CITATIONS",
                message="At least one citation is required."
            )

        if len(citation_ids) > self.MAX_CITATIONS:

            return self._reject(
                request_id=request_id,
                reason_code="TOO_MANY_CITATIONS",
                message="Citation count exceeds the allowed limit."
            )

        normalized_ids = []
        seen_ids = set()
        duplicate_count = 0

        # Normalize and remove duplicates.

        for article_id in citation_ids:

            try:

                normalized_id = self.normalize_article_id(
                    article_id
                )

            except ValueError:

                return self._reject(
                    request_id=request_id,
                    reason_code="INVALID_CITATION_FORMAT",
                    message="A citation has an invalid format."
                )

            if normalized_id in seen_ids:

                duplicate_count += 1
                continue

            seen_ids.add(normalized_id)

            normalized_ids.append(normalized_id)

        # Validate against the current context only.

        source_map = {
            source.article_id: source
            for source in context.sources
        }

        invalid_ids = tuple(
            article_id
            for article_id in normalized_ids
            if article_id not in source_map
        )

        # Reject the entire result if any ID is invalid.

        if invalid_ids:

            return self._reject(
                request_id=request_id,
                reason_code="UNAUTHORIZED_CITATION",
                message=(
                    "One or more citations are not "
                    "present in the grounding context."
                ),
                invalid_article_ids=invalid_ids,
                duplicate_count=duplicate_count
            )

        # Resolve metadata from trusted sources.

        resolved_citations = []

        for article_id in normalized_ids:

            source = source_map[article_id]

            resolved_citations.append(
                ResolvedCitation(
                    article_id=source.article_id,
                    title=source.title,
                    version=source.version,
                    source=source.source
                )
            )

        return CitationValidationResult(
            request_id=request_id,
            valid=True,
            reason_code="VALID_CITATIONS",
            message="All citations are valid.",
            citations=tuple(resolved_citations),
            duplicate_count=duplicate_count
        )
    