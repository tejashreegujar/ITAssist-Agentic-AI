"""Local content-addressed embedding cache; published corpus is authoritative."""
import hashlib
import json
import math
import sqlite3
from pathlib import Path
from functools import lru_cache
from threading import RLock
from typing import Protocol

MODEL = 'sentence-transformers/all-MiniLM-L6-v2'
LOCK = RLock()

class Encoder(Protocol):
    def encode(self, texts, **kwargs): ...

@lru_cache(maxsize=1)
def local_encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL)

def chunks(text, size=120, overlap=24):
    if not 0 <= overlap < size:
        raise ValueError('Invalid chunk configuration')
    words = text.split()
    for start in range(0, len(words), size-overlap):
        yield ' '.join(words[start:start+size])
        if start+size >= len(words):
            break

def unit(vector):
    values = [float(x) for x in vector]
    norm = math.sqrt(sum(x*x for x in values))
    if not values or not math.isfinite(norm) or norm == 0:
        raise ValueError('Invalid embedding')
    return [x/norm for x in values]

class VectorIndex:
    def __init__(self, path, encoder=None, model=MODEL):
        self.path = Path(path)
        self.encoder = encoder
        self.model = model

    def search(self, query, documents):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        entries = [(d['article_id'], d['title']+' '+c) for d in documents for c in chunks(d['content'])]
        if not entries:
            return {}
        keys = [hashlib.sha256(json.dumps([self.model, 'chunk-v1', t]).encode()).hexdigest() for _,t in entries]
        with LOCK:
            encoder = self.encoder if self.encoder is not None else local_encoder()
            q = unit(encoder.encode([query], normalize_embeddings=True)[0])
            from contextlib import closing
            with closing(sqlite3.connect(self.path, timeout=15)) as conn, conn:
                conn.execute('CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector TEXT NOT NULL)')
                cached = dict(conn.execute('SELECT key, vector FROM embeddings'))
                missing = {k:t for k,(_,t) in zip(keys,entries) if k not in cached}
                if missing:
                    vectors = encoder.encode(list(missing.values()), normalize_embeddings=True)
                    for k,v in zip(missing,vectors,strict=True):
                        cached[k] = json.dumps(unit(v), allow_nan=False)
                        conn.execute('INSERT OR REPLACE INTO embeddings VALUES (?,?)',(k,cached[k]))
                scores = {}
                for k,(aid,_) in zip(keys,entries):
                    v = unit(json.loads(cached[k]))
                    score = sum(a*b for a,b in zip(q,v,strict=True))
                    scores[aid] = max(scores.get(aid,-1), min(1.,score))
                return scores
