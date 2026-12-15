"""Optional local semantic reranking of accepted keyword results."""
import math
from app.knowledge.retriever import KeywordKnowledgeRetriever

class HybridKnowledgeRetriever(KeywordKnowledgeRetriever):
    def __init__(self, search_function=None, encoder=None):
        super().__init__(search_function)
        self.encoder = encoder

    @property
    def method(self):
        return 'hybrid'

    def retrieve(self, query, max_results=3):
        if type(max_results) is not int or not 1 <= max_results <= 10:
            raise ValueError("Invalid maximum result count.")
        candidates = super().retrieve(query, 10)
        if not candidates:
            return []
        if self.encoder is None:
            from sentence_transformers import SentenceTransformer
            self.encoder = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
        texts = [query] + [a['title'] + ' ' + a['content'] for a in candidates]
        vectors = self.encoder.encode(texts, normalize_embeddings=True)
        ranked = []
        for article, vector in zip(candidates, vectors[1:], strict=True):
            similarity = float(sum(float(x)*float(y) for x,y in zip(vectors[0], vector, strict=True)))
            if not math.isfinite(similarity):
                raise ValueError('Invalid semantic score')
            score = 0.7 * article['relevance_score'] + 0.3 * max(0., min(1., similarity))
            ranked.append({**article, 'semantic_score': similarity, 'hybrid_score': score})
        return sorted(ranked, key=lambda a: (-a['hybrid_score'], a['article_id']))[:max_results]
