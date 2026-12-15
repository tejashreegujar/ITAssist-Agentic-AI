"""Run from project root: python -m scripts.evaluate_retrieval."""
import json
import argparse
import math
from pathlib import Path
from time import perf_counter
from app.knowledge.runtime import RetrievalRuntime, build_retriever
from app.knowledge.repository import JsonKnowledgeRepository
from app.tools.knowledge_search import knowledge_search

CASES = [
    ('My VPN password is not working', {'KB001'}),
    ('I cannot access my mailbox', {'KB003'}),
    ('I forgot my remote access credentials', {'KB001'}),
    ('How do I configure a quantum network adapter?', set()),
    ('How do I repair a dishwasher?', set()),
]

def evaluate(retriever, cases):
    rows = []
    for query, expected in cases:
        start = perf_counter()
        ids = list(dict.fromkeys(a['article_id'] for a in retriever.retrieve(query)))
        elapsed = (perf_counter()-start)*1000
        hits = len(set(ids)&expected)
        rows.append(dict(query=query, expected=sorted(expected), retrieved=ids,
                         precision=hits/len(ids) if ids else 0,
                         recall=hits/len(expected) if expected else None,
                         rr=next((1/i for i,a in enumerate(ids,1) if a in expected),0),
                         false_accept=bool(ids) if not expected else None, latency_ms=elapsed,
                         diagnostics=getattr(retriever, "last_diagnostics", None)))
    positives = [r for r in rows if r['expected']]
    negatives = [r for r in rows if not r['expected']]
    mean = lambda values: sum(values)/len(values) if values else None
    return dict(rows=rows, precision_at_3=mean([r['precision'] for r in positives]),
                recall_at_3=mean([r['recall'] for r in positives]),
                mrr=mean([r['rr'] for r in positives]),
                false_acceptance_rate=mean([r['false_accept'] for r in negatives]))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--expanded", action="store_true")
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    cases = CASES
    if args.expanded:
        rows = json.loads((Path(__file__).resolve().parents[1]/"tests/fixtures/retrieval_benchmark.json").read_text(encoding="utf-8"))
        cases = [(r["query"], set(r["expected"])) for r in rows]
    runtime = RetrievalRuntime.from_env()
    repo = JsonKnowledgeRepository()
    docs = [d.model_dump(mode='json') for d in repo.get_published()]
    failed = False
    for mode in (False, True):
        r = build_retriever(runtime.model_copy(update={"hybrid": mode}), knowledge_search, repository=repo)
        if mode:
            start = perf_counter()
            r.index.search("IT support warmup", docs)
            print(json.dumps({"warmup_ms": (perf_counter()-start)*1000}), flush=True)
        result = evaluate(r, cases)
        latencies = sorted(row["latency_ms"] for row in result["rows"])
        p95 = latencies[math.ceil(.95*len(latencies))-1]
        print(json.dumps(dict(mode=r.method, settings=runtime.model_copy(update={"hybrid":mode}).model_dump(), p95_ms=p95, **result), indent=2), flush=True)
        if mode and args.gate:
            failed = any((row.get("diagnostics") or {}).get("status") != "ok" for row in result["rows"]) or not (result["precision_at_3"] >= .9 and result["recall_at_3"] >= .9 and result["mrr"] >= .9 and result["false_acceptance_rate"] == 0 and p95 < 200)
    if failed:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
