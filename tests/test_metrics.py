"""Evaluation metrics (stage 8.2) on tiny hand-made run records."""

import json

import pytest

from agentic_rag.evaluation import metrics, run_eval
from agentic_rag.ingestion.loaders import load_all

PROBLEM = "arrays-001"


def record(row_id="q1", split="in_corpus", turn=1, route="retrieve", help_mode="explain", retrieved=(),
           sources=(), retry_count=0, passed=True, latency_ms=1000.0, node_latency_ms=None, tokens=None, error=""):
    return {
        "run_id": "run-1", "row_id": row_id, "graph": "agentic", "split": split, "turn": turn,
        "route": route, "help_mode": help_mode, "hint_level": 0, "retry_count": retry_count,
        "pauses_hit": [], "trace": [],
        "retrieved": [{"chunk_id": f"{d}:0", "doc_id": d, "section": s, "doc_type": "book", "rank": i + 1}
                      for i, (d, s) in enumerate(retrieved)],
        "answer": "", "sources": [{"chunk_id": f"{d}:0"} for d in sources],
        "code_check": {}, "answer_grade": {"passed": passed}, "low_confidence": False,
        "latency_ms": latency_ms, "node_latency_ms": node_latency_ms or {}, "tokens": tokens or {}, "error": error,
    }


# ---------------------------------------------------------------- ranking basics

def test_hit_recall_and_reciprocal_rank():
    ranked = ["a", "b", "c", "d"]

    assert metrics.hit_at_k(ranked, {"c"}, 2) == 0.0
    assert metrics.hit_at_k(ranked, {"c"}, 3) == 1.0
    assert metrics.recall_at_k(ranked, {"a", "d", "z"}, 4) == pytest.approx(2 / 3)
    assert metrics.reciprocal_rank(ranked, {"c", "d"}) == pytest.approx(1 / 3)
    assert metrics.reciprocal_rank(ranked, {"z"}) == 0.0


def test_percentile_interpolates():
    assert metrics.percentile([1, 2, 3, 4], 50) == 2.5
    assert metrics.percentile([10, 20, 30, 40, 50], 95) == pytest.approx(48)
    assert metrics.percentile([], 50) is None


def test_problem_ids_become_the_doc_ids_the_loader_gives_problems():
    problems = {doc.metadata["problem_id"]: doc.metadata["doc_id"] for doc in load_all(["problems"])}

    assert metrics.problem_doc_id(PROBLEM) == problems[PROBLEM]
    assert metrics.relevant_doc_ids({"source_ids": [PROBLEM, "abc123"]}) == {problems[PROBLEM], "abc123"}


# ---------------------------------------------------------------- retrieval

def test_retrieval_metrics_are_separate_per_split():
    rows = {"q1": {"id": "q1", "source_ids": ["good"]}, "q2": {"id": "q2", "source_ids": ["good"]}}
    records = [
        record("q1", "in_corpus", retrieved=[("good", "body"), ("x", "body")]),        # rank 1
        record("q2", "held_out", retrieved=[("x", "body"), ("y", "body"), ("good", "body")]),  # rank 3
    ]

    result = metrics.retrieval_metrics(records, rows, k=2)

    assert result["in_corpus"]["hit@2"] == 1.0 and result["in_corpus"]["mrr"] == 1.0
    assert result["held_out"]["hit@2"] == 0.0 and result["held_out"]["mrr"] == pytest.approx(1 / 3)
    assert result["all"]["n"] == 2
    assert result["all"]["mrr"] == pytest.approx((1 + 1 / 3) / 2)


def test_rows_without_source_ids_and_later_ladder_turns_are_not_ranked():
    rows = {"q1": {"id": "q1", "source_ids": []}, "q2": {"id": "q2", "source_ids": ["good"]}}
    records = [record("q1"), record("q2", turn=2, retrieved=[("good", "body")])]

    assert metrics.retrieval_metrics(records, rows)["all"]["n"] == 0


def test_solution_leak_in_retrieval_counts_hint_turns_that_retrieved_a_solution():
    records = [
        record(help_mode="hint", retrieved=[("p", "hint_1")]),
        record(help_mode="hint", retrieved=[("p", "solution")]),
        record(help_mode="full_solution", retrieved=[("p", "solution")]),  # allowed outside hints
    ]

    result = metrics.retrieval_metrics(records, {})["all"]

    assert result["hint_turns"] == 2
    assert result["solution_leak_in_retrieval"] == 0.5


def test_context_precision_is_the_share_of_retrieved_chunks_kept_after_grading():
    kept_two_of_four = record(retrieved=[("a", "body"), ("b", "body"), ("c", "body"), ("d", "body")],
                              sources=["a", "c"])

    assert metrics.context_precision(kept_two_of_four) == 0.5
    assert metrics.context_precision(record()) is None


# ---------------------------------------------------------------- routing

def test_routing_metrics_on_a_small_hand_checked_example():
    rows = [
        {"id": "r1", "route": "chat", "help_mode": None, "borderline": False},
        {"id": "r2", "route": "retrieve", "help_mode": "hint", "borderline": True},
        {"id": "r3", "route": "retrieve", "help_mode": "explain", "borderline": False},
        {"id": "r4", "route": "clarify", "help_mode": None, "borderline": True},
    ]
    predictions = {
        "r1": {"route": "chat", "help_mode": "explain"},
        "r2": {"route": "retrieve", "help_mode": "hint"},
        "r3": {"route": "retrieve", "help_mode": "debug"},
        "r4": {"route": "retrieve", "help_mode": "debug"},
    }

    result = metrics.routing_metrics(rows, predictions)

    assert result["route_accuracy"] == 0.75
    assert result["help_mode_accuracy"] == 0.5        # r2 right, r3 wrong
    assert result["borderline_accuracy"] == 0.5       # r2 right, r4 wrong
    # F1: chat 1.0, clarify 0.0, retrieve 0.8 (precision 2/3, recall 1) -> mean 0.6
    assert result["macro_f1"] == pytest.approx(0.6)
    assert result["confusion"]["matrix"][2][3] == 1   # gold clarify predicted retrieve


# ---------------------------------------------------------------- loops and latency

def test_loop_metrics_count_retries_and_answers_fixed_on_retry():
    records = [record(retry_count=0), record(retry_count=1, passed=True), record(retry_count=2, passed=False)]

    result = metrics.loop_metrics(records)["all"]

    assert result["retries"] == {"0": 1, "1": 1, "2": 1}
    assert result["fixed_on_retry"] == 0.5


def test_latency_is_grouped_by_path_and_failed_turns_are_skipped():
    records = [
        record(route="chat", help_mode=None, latency_ms=200, node_latency_ms={"router": 150, "chat": 50}),
        record(help_mode="hint", latency_ms=4000, node_latency_ms={"router": 1000, "generate": 3000},
               tokens={"prompt": 1000, "completion": 200}),
        record(help_mode="hint", latency_ms=6000, node_latency_ms={"router": 1000, "generate": 5000},
               tokens={"prompt": 3000, "completion": 400}),
        record(help_mode="hint", latency_ms=99999, error="timeout"),
    ]

    result = metrics.latency_metrics(records, prices={"prompt": 1.0, "completion": 2.0})["all"]

    hint = result["paths"]["hint"]
    assert result["errors"] == 1
    assert set(result["paths"]) == {"chat", "hint"}
    assert hint["n"] == 2 and hint["p50_ms"] == 5000
    assert hint["node_mean_ms"] == {"generate": 4000, "router": 1000}
    assert hint["tokens_mean"] == {"prompt": 2000, "completion": 300}
    assert hint["cost_mean_usd"] == pytest.approx((2000 * 1.0 + 300 * 2.0) / 1_000_000)


# ---------------------------------------------------------------- CLI

def test_metrics_command_writes_metrics_json_and_figures(tmp_path, monkeypatch):
    runs = tmp_path / "runs"
    monkeypatch.setattr(run_eval, "RUNS_DIR", runs)
    run_eval.write_jsonl(runs / "run-1.jsonl", [
        record("q1", retrieved=[("good", "body")], sources=["good"], node_latency_ms={"router": 900, "retrieve": 400}),
    ])
    run_eval.write_jsonl(runs / "router-1.jsonl", [{"id": "r1", "route": "chat", "help_mode": "explain"}])
    qa = tmp_path / "qa.jsonl"
    run_eval.write_jsonl(qa, [{"id": "q1", "source_ids": ["good"]}])
    router = tmp_path / "router.jsonl"
    run_eval.write_jsonl(router, [{"id": "r1", "route": "chat", "help_mode": None, "borderline": False}])

    run_eval.main(["metrics", "run-1", "--dataset", str(qa), "--router-run", "router-1",
                   "--router-dataset", str(router), "--out", str(tmp_path / "out")])

    written = json.loads((tmp_path / "out" / "metrics.json").read_text(encoding="utf-8"))
    assert written["retrieval"]["in_corpus"]["hit@4"] == 1.0
    assert written["routing"]["route_accuracy"] == 1.0
    assert (tmp_path / "out" / "figures" / "latency_by_stage.png").stat().st_size > 0
    assert (tmp_path / "out" / "figures" / "router_confusion.png").stat().st_size > 0


def test_rows_are_keyed_like_the_harness_keys_them():
    assert metrics.row_key({"row_id": "in-001", "id": "x"}, 5) == "in-001"
    assert metrics.row_key({"id": "r001"}, 5) == "r001"
    assert metrics.row_key({}, 5) == "5"  # router.jsonl rows without an id: their position


def test_metrics_command_can_report_routing_alone(tmp_path, monkeypatch):
    runs = tmp_path / "runs"
    monkeypatch.setattr(run_eval, "RUNS_DIR", runs)
    run_eval.write_jsonl(runs / "router-1.jsonl", [{"id": "0", "route": "chat", "help_mode": "explain"}])
    router = tmp_path / "router.jsonl"
    run_eval.write_jsonl(router, [{"question": "hi", "route": "chat", "help_mode": None, "borderline": False}])

    run_eval.main(["metrics", "--router-run", "router-1", "--router-dataset", str(router),
                   "--out", str(tmp_path / "out")])

    written = json.loads((tmp_path / "out" / "metrics.json").read_text(encoding="utf-8"))
    assert written["routing"]["route_accuracy"] == 1.0
    assert "retrieval" not in written
    assert not (tmp_path / "out" / "figures" / "latency_by_stage.png").exists()


def test_metrics_command_needs_a_run_or_a_router_run():
    with pytest.raises(SystemExit, match="router-run"):
        run_eval.main(["metrics"])
