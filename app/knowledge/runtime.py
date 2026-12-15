"""Validated retrieval configuration and injectable construction boundary."""
import os
from pydantic import BaseModel, ConfigDict, Field
from app.knowledge.retriever import KeywordKnowledgeRetriever

class RetrievalRuntime(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid')
    hybrid: bool = False
    semantic_threshold: float = Field(default=.78, ge=0, le=1, allow_inf_nan=False)

    enhanced: bool = False
    semantic_margin: float = Field(default=.10, ge=0, le=2, allow_inf_nan=False)

    @classmethod
    def from_env(cls):
        return cls(hybrid=os.getenv('ITASSIST_HYBRID_RAG','false'),
                   semantic_threshold=os.getenv('ITASSIST_SEMANTIC_THRESHOLD','0.78'),
                   enhanced=os.getenv('ITASSIST_ENHANCED_RAG','false'),
                   semantic_margin=os.getenv('ITASSIST_SEMANTIC_MARGIN','0.10'))

def build_retriever(settings, search_function, *, repository=None, index=None):
    if not settings.hybrid:
        return KeywordKnowledgeRetriever(search_function)
    from app.knowledge.independent_hybrid import IndependentHybridRetriever
    return IndependentHybridRetriever(search_function, repository, index,
                                      threshold=settings.semantic_threshold, enhanced=settings.enhanced, margin=settings.semantic_margin)
