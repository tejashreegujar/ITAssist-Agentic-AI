"""Optional conservative retrieval policy; no article-specific routing."""
import re
import math
from dataclasses import dataclass

VOCABULARY = {'mailbox': 'email', 'notebook': 'laptop', 'wireless': 'wifi', 'sign in': 'login'}

def normalize_query(query):
    for term, replacement in VOCABULARY.items():
        query = re.sub(r'\b'+re.escape(term)+r'\b', replacement, query, flags=re.I)
    return query

@dataclass(frozen=True)
class SemanticPolicy:
    threshold: float
    margin: float = .10

    def decide(self, score, runner_up):
        if not math.isfinite(score) or not math.isfinite(runner_up):
            return 'INVALID_SCORE'
        if score < self.threshold:
            return 'BELOW_THRESHOLD'
        if score-runner_up < self.margin:
            return 'AMBIGUOUS_CANDIDATE'
        return 'SEMANTIC_MARGIN_ACCEPTED'

def reciprocal_rank_fusion(keyword_ids, semantic_ids, k=60):
    scores = {}
    for ranking in (keyword_ids, semantic_ids):
        for rank, aid in enumerate(dict.fromkeys(ranking), 1):
            scores[aid] = scores.get(aid, 0.) + 1/(k+rank)
    return scores
