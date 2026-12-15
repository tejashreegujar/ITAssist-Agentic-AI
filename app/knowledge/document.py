
from datetime import datetime
from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)


# ==========================================
# Document lifecycle status
# ==========================================

class DocumentStatus(str, Enum):

    DRAFT = "draft"

    PUBLISHED = "published"

    ARCHIVED = "archived"


# ==========================================
# Enterprise knowledge document
# ==========================================

class KnowledgeDocument(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True
    )

    # Identity

    article_id: str = Field(
        min_length=1,
        max_length=50,
        pattern=r"^[A-Z0-9][A-Z0-9_-]*$"
    )

    title: str = Field(
        min_length=1,
        max_length=250
    )

    category: str = Field(
        min_length=1,
        max_length=100
    )

    # Content

    content: str = Field(
        min_length=1,
        max_length=50000
    )

    keywords: list[str] = Field(
        default_factory=list
    )

    tags: list[str] = Field(
        default_factory=list
    )

    # Governance

    status: DocumentStatus = DocumentStatus.DRAFT

    version: int = Field(
        default=1,
        ge=1
    )

    source: str = Field(
        min_length=1,
        max_length=500
    )

    owner: str | None = None

    # Audit metadata

    created_at: datetime | None = None

    updated_at: datetime | None = None

    # ======================================
    # Normalize article identifier
    # ======================================

    @field_validator("article_id", mode="before")
    @classmethod
    def normalize_article_id(cls, value):

        if not isinstance(value, str):

            raise ValueError(
                "Article ID must be a string."
            )

        return value.strip().upper()

    # ======================================
    # Normalize keywords and tags
    # ======================================

    @field_validator("keywords", "tags")
    @classmethod
    def normalize_string_list(cls, values):

        normalized = []

        for value in values:

            cleaned = value.strip().lower()

            if cleaned and cleaned not in normalized:

                normalized.append(cleaned)

        return normalized

    # ======================================
    # Validate timestamps
    # ======================================

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_timezone(cls, value):

        if value is not None:

            if (
                value.tzinfo is None
                or value.utcoffset() is None
            ):

                raise ValueError(
                    "Timestamp must include a timezone."
                )

        return value

    @model_validator(mode="after")
    def validate_document_dates(self):

        if (
            self.created_at is not None
            and self.updated_at is not None
            and self.updated_at < self.created_at
        ):

            raise ValueError(
                "Updated timestamp cannot precede "
                "the creation timestamp."
            )

        return self

    # ======================================
    # Document eligibility
    # ======================================

    @property
    def is_searchable(self) -> bool:

        return self.status == DocumentStatus.PUBLISHED

    # ======================================
    # Source reference
    # ======================================

    @property
    def source_reference(self) -> str:

        return (
            f"{self.article_id} "
            f"(version {self.version})"
        )
