from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)


# ==========================================
# Trusted Knowledge Source
# ==========================================

class KnowledgeSource(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    article_id: str = Field(
        min_length=1,
        max_length=50
    )

    title: str = Field(
        min_length=1,
        max_length=250
    )

    content: str = Field(
        min_length=1,
        max_length=50000
    )

    version: int = Field(
        default=1,
        ge=1
    )

    source: str = Field(
        min_length=1,
        max_length=500
    )

    relevance_score: float = Field(
        ge=0.0,
        le=1.0
    )

    query_coverage: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0
    )

    @field_validator("article_id")
    @classmethod
    def normalize_article_id(
        cls,
        value: str
    ) -> str:

        return value.strip().upper()

    @property
    def citation_reference(self) -> str:

        return (
            f"{self.article_id} "
            f"(version {self.version})"
        )


# ==========================================
# Grounding Context
# ==========================================

class GroundingContext(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    request_id: str = Field(
        min_length=1
    )

    query: str = Field(
        min_length=1,
        max_length=4000
    )

    sources: list[KnowledgeSource] = Field(
        min_length=1,
        max_length=10
    )

    @model_validator(mode="after")
    def validate_unique_sources(self):

        article_ids = [
            source.article_id
            for source in self.sources
        ]

        if len(article_ids) != len(set(article_ids)):

            raise ValueError(
                "Duplicate knowledge source IDs "
                "are not allowed."
            )

        return self

    @property
    def source_count(self) -> int:

        return len(self.sources)

    @property
    def allowed_article_ids(self) -> set[str]:

        return {
            source.article_id
            for source in self.sources
        }


# ==========================================
# Structured LLM Output
# ==========================================

class GeneratedKnowledgeAnswer(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    answer: str = Field(
        min_length=1,
        max_length=12000,
        description=(
            "Answer based only on the supplied "
            "knowledge sources."
        )
    )

    cited_article_ids: list[str] = Field(
        max_length=10,
        description=(
            "Article IDs used to generate the answer. "
            "Use only supplied article IDs."
        )
    )

    insufficient_evidence: bool = Field(
        description=(
            "True when the supplied sources do not "
            "contain enough information to answer."
        )
    )

    @field_validator("cited_article_ids")
    @classmethod
    def normalize_citation_ids(
        cls,
        values: list[str]
    ) -> list[str]:

        normalized = []

        for value in values:

            article_id = value.strip().upper()

            if not article_id:

                raise ValueError(
                    "Citation ID cannot be empty."
                )

            if article_id not in normalized:

                normalized.append(article_id)

        return normalized


# ==========================================
# Final Trusted Citation Metadata
# ==========================================

class KnowledgeCitation(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    article_id: str = Field(min_length=1)

    title: str = Field(min_length=1)

    version: int = Field(ge=1)

    source: str = Field(min_length=1)

    relevance_score: float = Field(
        ge=0.0,
        le=1.0
    )


# ==========================================
# Final Grounded Response
# ==========================================

class GroundedResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    request_id: str = Field(min_length=1)

    answer: str = Field(min_length=1)

    status: Literal[
        "success",
        "insufficient_evidence",
        "invalid_citations",
        "generation_failed"
    ]

    citations: list[KnowledgeCitation] = Field(
        default_factory=list,
        max_length=10
    )

    citation_validated: bool = False

    error_code: str | None = None

    @model_validator(mode="after")
    def validate_response_status(self):

        if self.status == "success":

            if not self.citation_validated:

                raise ValueError(
                    "Successful responses require "
                    "validated citations."
                )

            if not self.citations:

                raise ValueError(
                    "Successful responses require "
                    "at least one citation."
                )

            if self.error_code is not None:

                raise ValueError(
                    "Successful responses cannot "
                    "contain an error code."
                )

        else:

            if self.citation_validated:

                raise ValueError(
                    "Fallback responses cannot be "
                    "marked as citation validated."
                )

            if self.citations:

                raise ValueError(
                    "Fallback responses cannot "
                    "contain validated citations."
                )

        return self

    @property
    def citation_count(self) -> int:

        return len(self.citations)

    @property
    def success(self) -> bool:

        return self.status == "success"