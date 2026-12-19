from agentic_rag.evaluation.metrics import (
    accuracy,
    compute_metrics,
    context_precision,
    hit_at_k,
    macro_f1,
    mrr,
    percentile,
    recall_at_k,
    retry_distribution,
)


def test_exact_routing_metrics():
    assert accuracy(["chat", "retrieve", "clarify"], ["chat", "clarify", "clarify"]) == 2 / 3
    assert macro_f1(["chat", "retrieve"], ["chat", "chat"]) >= 0


def test_retrieval_metrics():
    assert hit_at_k(["a", "b"], ["b"], 2) == 1
    assert recall_at_k(["a", "b"], ["b", "c"], 2) == 0.5
    assert mrr(["a", "b"], ["b"]) == 0.5
    assert context_precision([{"doc_id": "b"}, {"doc_id": "c"}], ["b"]) == 0.5


def test_loop_and_latency_metrics():
    assert retry_distribution([{"retry_count": 0}, {"retry_count": 2}, {"retry_count": 0}]) == {
        0: 2,
        2: 1,
    }
    assert percentile([1, 2, 3, 4], 0.5) == 2.5


def test_compute_metrics_groups_records_by_split():
    records = [
        {
            "row_id": "qa-1",
            "question": "in corpus",
            "split": "in_corpus",
            "route": "retrieve",
            "retrieved": [{"doc_id": "doc-1", "section": "problem"}],
            "latency_ms": 10,
            "tokens": {"prompt": 4, "completion": 2},
        },
        {
            "row_id": "qa-2",
            "question": "held out",
            "split": "held_out",
            "route": "chat",
            "retrieved": [],
            "latency_ms": 20,
            "tokens": {"prompt": 3, "completion": 1},
        },
    ]

    metrics = compute_metrics(
        records,
        [{"row_id": "qa-1", "source_ids": ["doc-1"]}, {"row_id": "qa-2", "source_ids": []}],
        [{"question": "in corpus", "route": "retrieve"}],
    )

    assert set(metrics["splits"]) == {"all", "in_corpus", "held_out"}
    assert metrics["splits"]["in_corpus"]["retrieval"]["hit_at_5"] == 1
    assert metrics["splits"]["held_out"]["retrieval"]["hit_at_5"] == 0
    assert metrics["splits"]["all"]["latency"]["tokens"]["retrieve"] == {
        "prompt": 4,
        "completion": 2,
        "cost": 0,
    }