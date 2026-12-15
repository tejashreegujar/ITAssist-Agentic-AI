"""Compare the previous and new policy with the same real embedding index."""
import json
from pathlib import Path
from unittest.mock import patch
from dotenv import load_dotenv
from app.knowledge.runtime import RetrievalRuntime, build_retriever
from app.tools.knowledge_search import knowledge_search
from scripts.evaluate_retrieval import evaluate

EXTRA = [
    ('My VPN password is not working', {'KB001'}),
    ('I cannot access my company mailbox', {'KB003'}),
    ('My laptop is running very slowly', {'KB002'}),
    ('How do I connect to the wireless network?', {'KB004'}),
    ('How do I repair my dishwasher?', set()),
    ('How do I connect to wifi with static IP?', set()),
    ('My laptop is running very slowly after a broken screen', set()),
    ('How do I connect a printer to wifi?', set()),
    ('How do I connect to wifi and reset my VPN password?', set()),
]


def main():
    load_dotenv(override=True)
    settings=RetrievalRuntime.from_env()
    if not settings.hybrid or not settings.enhanced:
        raise SystemExit('Enable hybrid and enhanced retrieval before evaluation.')
    fixture=Path(__file__).resolve().parents[1]/'tests/fixtures/retrieval_benchmark.json'
    cases=[(r['query'],set(r['expected'])) for r in json.loads(fixture.read_text(encoding='utf-8'))]
    r=build_retriever(settings,knowledge_search)
    with patch('app.knowledge.independent_hybrid.recovery_query', side_effect=lambda q:q):
        before=evaluate(r,cases)
    after=evaluate(r,cases)
    extra=evaluate(r,EXTRA)
    metrics=('precision_at_3','recall_at_3','mrr','false_acceptance_rate')
    for name, result in (
        ("before", before),
        ("after", after),
        ("extra", extra),
    ):
        summary = {
            "suite": name,
            **{k: result[k] for k in metrics}
        }

        print(json.dumps(summary), flush=True)

        for row in result["rows"]:
            print(
                json.dumps({"suite": name, **row}),
                flush=True
            )

    healthy = all(
        (row.get("diagnostics") or {}).get("status") == "ok"
        for result in (before, after, extra)
        for row in result["rows"]
    )

    no_regression = (
        all(
            after[k] >= before[k] - 1e-9
            for k in metrics[:3]
        )
        and after["false_acceptance_rate"] == 0
    )

    exact = all(
        set(row["retrieved"]) == set(row["expected"])
        for row in extra["rows"]
    )

    passed = healthy and no_regression and exact

    print(
        json.dumps({
            "healthy": healthy,
            "no_regression": no_regression,
            "extra_exact": exact,
            "gate": "PASS" if passed else "FAIL"
        }),
        flush=True
    )

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())