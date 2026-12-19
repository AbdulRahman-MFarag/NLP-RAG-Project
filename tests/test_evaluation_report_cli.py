import json

from agentic_rag.evaluation import run_eval
from agentic_rag.evaluation.harness import run
from agentic_rag.evaluation.run_eval import command_metrics, command_report


def test_fake_run_metrics_and_report_pipeline(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    dataset = tmp_path / "qa.jsonl"
    rows = [
        {
            "row_id": "hint-1",
            "question": "Give me a hint for hash tables.",
            "help_mode": "hint",
            "split": "held_out",
            "gold_answer": "Consider a hash map.",
            "source_ids": ["hash"],
        },
        {
            "row_id": "full-1",
            "question": "Write the full solution for hash tables.",
            "help_mode": "full_solution",
            "split": "held_out",
            "gold_answer": "Use a hash map.",
            "source_ids": ["hash"],
        },
        {
            "row_id": "unknown-1",
            "question": "What is the refund policy?",
            "help_mode": "explain",
            "split": "in_corpus",
            "gold_answer": "Not found in the DSA corpus.",
            "source_ids": [],
        },
    ]
    dataset.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    runs_dir = tmp_path / "docs" / "results" / "runs"
    results_dir = tmp_path / "docs" / "results"
    monkeypatch.setattr(run_eval, "RUNS_DIR", runs_dir)
    agentic_id = run("agentic", str(dataset), fake_mode=True)
    baseline_id = run("baseline", str(dataset), fake_mode=True)

    command_metrics(
        type(
            "Args",
            (),
            {
                "run_id": agentic_id,
                "router_run": None,
                "dataset": str(dataset),
                "router_dataset": "",
                "k": 4,
                "out": str(results_dir),
            },
        )()
    )
    assert (results_dir / "metrics.json").is_file()
    command_report(
        type(
            "Args",
            (),
            {
                "agentic_run": agentic_id,
                "baseline_run": baseline_id,
                "dataset": str(dataset),
                "runs_dir": str(runs_dir),
                "labels": str(tmp_path / "judge_labels.jsonl"),
                "metrics": str(results_dir / "metrics.json"),
                "out": str(results_dir / "RESULTS.md"),
                "fake_judge": True,
                "force_judge": False,
            },
        )()
    )

    report = (results_dir / "RESULTS.md").read_text(encoding="utf-8")
    assert "Held-out headline comparison" in report
    assert "Task metrics by split" in report
    assert "Human validation of the judge" in report
    assert "Example traces" in report
    assert "scripted_fake" in report
    assert "judge mode `scripted_fake`" in report
    assert (runs_dir / f"{agentic_id}.judged.jsonl").is_file()
    assert (runs_dir / f"{baseline_id}.judged.jsonl").is_file()
    assert "Wrote" in capsys.readouterr().out
