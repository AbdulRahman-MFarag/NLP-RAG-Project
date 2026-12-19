from agentic_rag.evaluation.results import (
    bootstrap_interval,
    compare_metrics,
    render_results_report,
)


def _record(graph, row_id, split, help_mode, judge, **extra):
    return {
        "run_id": f"{graph}-run",
        "graph": graph,
        "row_id": row_id,
        "split": split,
        "help_mode": help_mode,
        "answer": extra.pop("answer", "An answer."),
        "trace": ["router: retrieve", "generate: answer"],
        "judge": judge,
        "execution_mode": "scripted_fake",
        **extra,
    }


def test_bootstrap_is_reproducible_and_returns_missing_for_empty_samples():
    assert bootstrap_interval([1.0, 0.0, 1.0], seed=2) == bootstrap_interval(
        [1.0, 0.0, 1.0], seed=2
    )
    assert bootstrap_interval([]) == {"n": 0, "mean": None, "lower": None, "upper": None}


def test_task_metrics_are_split_and_baseline_comparison_marks_clear_improvement():
    rows = [
        {"row_id": "hint", "split": "held_out", "help_mode": "hint", "source_ids": ["bfs"]},
        {"row_id": "full", "split": "held_out", "help_mode": "full_solution", "source_ids": ["bfs"]},
        {"row_id": "unknown", "split": "in_corpus", "help_mode": "explain", "source_ids": [],
         "gold_answer": "Not found in the corpus."},
    ]
    good = {
        "faithful": True,
        "relevant": True,
        "correct": True,
        "hint_useful": True,
        "hint_leaks": False,
    }
    poor = {**good, "faithful": False, "correct": False, "hint_useful": False, "hint_leaks": True}
    records = [
        _record("agentic", "hint", "held_out", "hint", good),
        _record("baseline", "hint", "held_out", "hint", poor),
        _record(
            "agentic", "full", "held_out", "full_solution", good,
            code_check={"ran": True, "ok": True},
        ),
        _record(
            "baseline", "full", "held_out", "full_solution", poor,
            code_check={"ran": True, "ok": False},
        ),
        _record(
            "agentic", "unknown", "in_corpus", "explain", good,
            answer="This information was not found.",
        ),
        _record("baseline", "unknown", "in_corpus", "explain", poor, answer="It is a guess."),
    ]

    result = compare_metrics(records, rows)

    assert result["held_out"]["hint_usefulness"]["agentic"]["mean"] == 1.0
    assert result["held_out"]["hint_usefulness_level_1"]["agentic"]["mean"] == 1.0
    assert result["held_out"]["hint_leak_rate"]["baseline"]["mean"] == 1.0
    assert result["held_out"]["compile_rate"]["agentic"]["mean"] == 1.0
    assert result["in_corpus"]["unanswerable_handling"]["agentic"]["mean"] == 1.0


def test_report_contains_headline_calibration_traces_figures_and_provenance(tmp_path):
    rows = [
        {"row_id": "hint", "split": "held_out", "help_mode": "hint", "source_ids": ["bfs"]},
        {"row_id": "solution", "split": "held_out", "help_mode": "full_solution", "source_ids": ["bfs"]},
        {"row_id": "unanswerable", "split": "in_corpus", "help_mode": "explain",
         "source_ids": [], "gold_answer": "Not found."},
    ]
    judge = {
        "faithful": True,
        "relevant": True,
        "correct": True,
        "hint_useful": True,
        "hint_leaks": False,
    }
    agentic = [
        _record("agentic", "hint", "held_out", "hint", judge),
        _record("agentic", "solution", "held_out", "full_solution", judge),
        _record("agentic", "unanswerable", "in_corpus", "explain", judge,
                answer="Not found."),
    ]
    baseline = [
        _record("baseline", "hint", "held_out", "hint", judge),
        _record("baseline", "solution", "held_out", "full_solution", judge),
        _record("baseline", "unanswerable", "in_corpus", "explain", judge,
                answer="Not found."),
    ]
    figures = tmp_path / "figures"
    figures.mkdir()
    (figures / "router_confusion.png").write_bytes(b"png")

    report = render_results_report(
        agentic,
        baseline,
        rows,
        labels=[],
        metrics_json={
            "run_id": "metrics-run",
            "routing": {
                "n": 2,
                "route_accuracy": 0.5,
                "help_mode_accuracy": 1.0,
                "macro_f1": 0.4,
                "borderline_accuracy": None,
            },
            "retrieval": {
                "held_out": {
                    "n": 2,
                    "hit@4": 0.5,
                    "recall@4": 0.5,
                    "mrr": 0.25,
                    "context_precision": 0.8,
                    "solution_leak_in_retrieval": 0.0,
                }
            },
        },
        results_dir=tmp_path,
    )

    assert "Held-out headline comparison" in report
    assert "Task metrics by split" in report
    assert "Hint usefulness by ladder level" in report
    assert "Human validation of the judge" in report
    assert "0/30 required" in report
    assert "Example traces" in report
    assert "Hint: `hint`" in report
    assert "Full solution: `solution`" in report
    assert "Unanswerable: `unanswerable`" in report
    assert "![Router confusion matrix](figures/router_confusion.png)" in report
    assert "Router metrics (`n=2`)" in report
    assert "| held_out | 2 | 0.500 | 0.500 | 0.250 | 0.800 | 0.000 |" in report
    assert "Scripted fake records validate" in report
    assert "8.2 metrics file was available" in report


def test_report_bolds_only_an_improvement_with_non_overlapping_intervals():
    rows = [
        {"row_id": f"h{index}", "split": "held_out", "help_mode": "hint", "source_ids": ["bfs"]}
        for index in range(2)
    ]
    good = {
        "faithful": True,
        "relevant": True,
        "correct": True,
        "hint_useful": True,
        "hint_leaks": False,
    }
    bad = {**good, "hint_useful": False, "hint_leaks": True}
    agentic = [
        _record("agentic", row["row_id"], "held_out", "hint", good) for row in rows
    ]
    baseline = [
        _record("baseline", row["row_id"], "held_out", "hint", bad) for row in rows
    ]

    report = render_results_report(agentic, baseline, rows)

    assert "**100.0% [100.0%, 100.0%] (n=2)**" in report
    assert "**0.0% [0.0%, 0.0%] (n=2)**" in report


def test_report_bolds_baseline_when_it_has_the_clear_improvement():
    rows = [
        {"row_id": f"h{index}", "split": "held_out", "help_mode": "hint", "source_ids": ["bfs"]}
        for index in range(2)
    ]
    good = {
        "faithful": True,
        "relevant": True,
        "correct": True,
        "hint_useful": True,
        "hint_leaks": False,
    }
    bad = {**good, "hint_useful": False, "hint_leaks": True}
    agentic = [
        _record("agentic", row["row_id"], "held_out", "hint", bad) for row in rows
    ]
    baseline = [
        _record("baseline", row["row_id"], "held_out", "hint", good) for row in rows
    ]

    report = render_results_report(agentic, baseline, rows)

    assert "| Hint usefulness | 0.0% [0.0%, 0.0%] (n=2) | **100.0% [100.0%, 100.0%] (n=2)** |" in report
