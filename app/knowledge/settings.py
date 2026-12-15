
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)


class RetrievalSettings(BaseModel):

    model_config = ConfigDict(
        frozen=True,
        extra="forbid"
    )

    # Field importance

    title_weight: float = Field(
        default=0.35,
        ge=0,
        le=1
    )

    category_weight: float = Field(
        default=0.20,
        ge=0,
        le=1
    )

    keyword_weight: float = Field(
        default=0.30,
        ge=0,
        le=1
    )

    content_weight: float = Field(
        default=0.15,
        ge=0,
        le=1
    )

    # Final score components

    field_match_weight: float = Field(
        default=0.60,
        ge=0,
        le=1
    )

    coverage_weight: float = Field(
        default=0.40,
        ge=0,
        le=1
    )

    # Retrieval limits

    default_top_k: int = Field(
        default=3,
        ge=1,
        le=10
    )

    max_top_k: int = Field(
        default=10,
        ge=1,
        le=10
    )

    @model_validator(mode="after")
    def validate_weights(self):

        field_total = (
            self.title_weight
            + self.category_weight
            + self.keyword_weight
            + self.content_weight
        )

        if abs(field_total - 1.0) > 0.000001:

            raise ValueError(
                "Field weights must sum to 1.0."
            )

        final_total = (
            self.field_match_weight
            + self.coverage_weight
        )

        if abs(final_total - 1.0) > 0.000001:

            raise ValueError(
                "Final scoring weights must sum to 1.0."
            )

        if self.default_top_k > self.max_top_k:

            raise ValueError(
                "default_top_k cannot exceed max_top_k."
            )

        return self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)


class RetrievalSettings(BaseModel):

    model_config = ConfigDict(
        frozen=True,
        extra="forbid"
    )

    title_weight: float = Field(
        default=0.35, ge=0, le=1
    )

    category_weight: float = Field(
        default=0.20, ge=0, le=1
    )

    keyword_weight: float = Field(
        default=0.30, ge=0, le=1
    )

    content_weight: float = Field(
        default=0.15, ge=0, le=1
    )

    field_match_weight: float = Field(
        default=0.60, ge=0, le=1
    )

    coverage_weight: float = Field(
        default=0.40, ge=0, le=1
    )

    default_top_k: int = Field(
        default=3, ge=1, le=10
    )

    max_top_k: int = Field(
        default=10, ge=1, le=10
    )

    @model_validator(mode="after")
    def validate_weights(self):

        field_total = (
            self.title_weight
            + self.category_weight
            + self.keyword_weight
            + self.content_weight
        )

        if abs(field_total - 1.0) > 0.000001:

            raise ValueError(
                "Field weights must sum to 1.0."
            )

        final_total = (
            self.field_match_weight
            + self.coverage_weight
        )

        if abs(final_total - 1.0) > 0.000001:

            raise ValueError(
                "Final scoring weights must sum to 1.0."
            )

        if self.default_top_k > self.max_top_k:

            raise ValueError(
                "default_top_k cannot exceed max_top_k."
            )

        return self


class AcceptanceSettings(BaseModel):

    model_config = ConfigDict(
        frozen=True,
        extra="forbid"
    )

    minimum_relevance_score: float = Field(
        default=0.20,
        ge=0,
        le=1
    )

    minimum_meaningful_coverage: float = Field(
        default=0.70,
        ge=0,
        le=1
    )

    minimum_anchor_matches: int = Field(
        default=1,
        ge=1
    )

    minimum_relative_score: float = Field(
        default=0.65,
        ge=0,
        le=1
    )

    generic_query_terms: frozenset[str] = Field(
        default_factory=lambda: frozenset({
            "not",
            "working",
            "work",
            "cannot",
            "unable",
            "issue",
            "issues",
            "problem",
            "problems",
            "configure",
            "troubleshoot",
            "troubleshooting",
            "fix",
            "error",
            "errors",
            "failed",
            "failure"
        })
    )


DEFAULT_RETRIEVAL_SETTINGS = RetrievalSettings()

DEFAULT_ACCEPTANCE_SETTINGS = AcceptanceSettings()

