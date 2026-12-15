
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


KnowledgeStatus = Literal[
    "success",
    "no_match",
    "invalid_request",
    "failed"
]


# ==========================================
# Knowledge request contract
# ==========================================

class KnowledgeRequest(BaseModel):

    request_id: str = Field(
        min_length=1
    )

    query: str = Field(
        min_length=1,
        max_length=4000
    )

    max_results: int = Field(
        default=3,
        ge=1,
        le=10
    )

    @field_validator("query", "request_id", mode="before")
    @classmethod
    def normalize_text(cls, value):

        if not isinstance(value, str):
            raise ValueError("Expected a text value.")

        value = value.strip()

        if not value:
            raise ValueError("Value cannot be empty.")

        return value


# ==========================================
# Knowledge result contract
# ==========================================

class KnowledgeResult(BaseModel):

    request_id: str

    query: str

    status: KnowledgeStatus

    articles: list[dict[str, Any]] = Field(
        default_factory=list
    )

    message: str = ""

    retrieval_method: str = "keyword"

    execution_time_ms: float = Field(
        default=0,
        ge=0
    )

    error_code: str | None = None

    @property
    def result_count(self) -> int:

        return len(self.articles)

    @property
    def success(self) -> bool:

        return self.status in (
            "success",
            "no_match"
        )
