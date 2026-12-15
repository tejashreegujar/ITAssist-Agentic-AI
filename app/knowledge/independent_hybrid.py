"""Independent semantic candidates, conservative semantic acceptance and rank fusion."""
import logging
import math
from app.knowledge.query_scope import requires_clarification
from app.knowledge.evidence_recovery import recovery_query, recovery_reason
from app.knowledge.retrieval_quality import normalize_query, SemanticPolicy, reciprocal_rank_fusion
from pathlib import Path
from app.knowledge.retriever import KeywordKnowledgeRetriever
from app.knowledge.repository import JsonKnowledgeRepository
from app.knowledge.vector_index import VectorIndex
from app.knowledge.preprocessor import preprocess_query
from app.knowledge.scoring import RelevanceScorer

class IndependentHybridRetriever(KeywordKnowledgeRetriever):
    def __init__(self, search_function=None, repository=None, index=None, *, threshold=.78, enhanced=False, margin=.10):
        super().__init__(search_function)
        if not 0 <= threshold <= 1:
            raise ValueError("Invalid semantic threshold")
        self.threshold = threshold
        self.enhanced = enhanced
        self.policy = SemanticPolicy(threshold, margin)
        self.last_diagnostics = {}
        self.repository = repository if repository is not None else JsonKnowledgeRepository()
        self.index = index if index is not None else VectorIndex(Path(__file__).resolve().parents[2]/'data'/'knowledge_vectors.db')

    @property
    def method(self):
        return 'hybrid'

    def retrieve(self, query, max_results=3):
        if type(max_results) is not int or not 1 <= max_results <= 10:
            raise ValueError('Invalid maximum result count')
        self.last_diagnostics = {"status": "started", "candidates": {}}
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Knowledge query cannot be empty.")
        if requires_clarification(query):
            self.last_diagnostics.update(status="ok", scope_reason="MULTI_INTENT")
            return []
        search_query = normalize_query(query) if self.enhanced else query
        keyword = super().retrieve(search_query, 10)
        processed = preprocess_query(query)
        if processed.is_empty:
            return keyword[:max_results]
        try:
            docs = [d.model_dump(mode='json') for d in self.repository.get_published()]
            scores = self.index.search(search_query, docs)
            ranked = sorted(((aid, score) for aid, score in scores.items() if aid in {d["article_id"] for d in docs}), key=lambda item: (-item[1], item[0]))
            if any(not math.isfinite(score) for _, score in ranked):
                raise ValueError("Invalid semantic score")
            self.last_diagnostics["status"] = "ok"
            by_id = {d['article_id']:d for d in docs}
            merged = {a['article_id']:dict(a) for a in keyword if a['article_id'] in by_id}
            for aid, similarity in scores.items():
                if aid not in by_id:
                    continue
                reason = "KEYWORD_ACCEPTED" if aid in merged else "SEMANTIC_THRESHOLD" if similarity >= self.threshold else "BELOW_THRESHOLD"
                if self.enhanced and aid not in merged:
                    runner = max((v for other, v in ranked if other != aid), default=-1.)
                    reason = self.policy.decide(similarity, runner)
                self.last_diagnostics["candidates"][aid] = {"score": similarity, "reason": reason}
                if aid in merged or reason not in {"SEMANTIC_THRESHOLD", "SEMANTIC_MARGIN_ACCEPTED"}:
                    continue
                d = by_id[aid]
                lexical = RelevanceScorer().score(query=processed, article=d)
                merged[aid] = {**d, 'score': similarity, 'relevance_score': similarity,
                    'query_coverage': lexical.query_coverage, 'matched_terms': list(lexical.matched_terms),
                    'unmatched_terms': list(lexical.unmatched_terms), 'score_breakdown': lexical.to_dict(),
                    'query_tokens': list(processed.tokens), 'acceptance': {'accepted':True,'reason_code':reason}}
            # Only recover a primary no-match. Keep original vector scores and
            # require the existing keyword acceptance policy plus unique rank.
            if self.enhanced and not merged and ranked:
                alternate = recovery_query(search_query)
                if alternate != search_query:
                    recovered = super().retrieve(alternate, 10)
                    lexical_by_id = {a['article_id']: a for a in recovered}
                    aid, score = ranked[0]
                    runner = ranked[1][1] if len(ranked) > 1 else -1.
                    reason = recovery_reason(score, runner, self.policy.margin,
                                             aid in lexical_by_id)
                    self.last_diagnostics['recovery'] = {
                        'candidate': aid, 'reason': reason,
                        'margin': score - runner,
                        'lexical_accepted': aid in lexical_by_id,
                    }
                    if reason == 'LEXICAL_SEMANTIC_RECOVERY':
                        article = dict(lexical_by_id[aid])
                        article['acceptance'] = {**article.get('acceptance', {}),
                                                 'accepted': True, 'reason_code': reason}
                        merged[aid] = article
                        keyword = [article]
                        self.last_diagnostics['candidates'][aid]['reason'] = reason
            for aid,a in merged.items():
                s = max(0.,scores.get(aid,0.))
                a['semantic_score'] = s
                a['hybrid_score'] = .7*a['relevance_score']+.3*s
            if self.enhanced:
                fused = reciprocal_rank_fusion([a["article_id"] for a in keyword if a["article_id"] in merged], [aid for aid, _ in ranked if aid in merged])
                for aid, article in merged.items():
                    article["hybrid_score"] = fused[aid]
            return sorted(merged.values(),key=lambda a:(-a['hybrid_score'],a['article_id']))[:max_results]
        except Exception as exc:
            self.last_diagnostics["status"] = "keyword_fallback"
            logging.getLogger(__name__).warning('Semantic retrieval unavailable: %s',type(exc).__name__)
            return keyword[:max_results]
