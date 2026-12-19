import json
from pathlib import Path

from agentic_rag.api.fake import ScriptedFakeRuntime
from agentic_rag import llm
from agentic_rag.evaluation.harness import run
from agentic_rag.retrieval import store


def test_harness_writes_valid_fake_records(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dataset = Path("qa.jsonl")
    dataset.write_text(
        "\n".join([
            json.dumps({"row_id": "q1", "question": "Explain binary search.", "split": "in_corpus"}),
            json.dumps(
                {
                    "row_id": "q2",
                    "question": "Give me a hint.",
                    "help_mode": "hint",
                    "split": "held_out",
                }
            ),
            json.dumps({"row_id": "q3", "question": "Hello", "split": "in_corpus"}),
        ]),
        encoding="utf-8",
    )

    run_id = run("agentic", str(dataset), limit=3, fake_mode=True)
    records = [
        json.loads(line)
        for line in (tmp_path / "docs/results/runs" / f"{run_id}.jsonl").read_text(
            encoding="utf-8"
        ).splitlines()
    ]

    assert len(records) == 5
    assert {record["row_id"] for record in records} == {"q1", "q2", "q3"}
    assert all(record["run_id"] == run_id for record in records)
    hint_turns = [record["turn"] for record in records if record["row_id"] == "q2"]
    assert hint_turns == [1, 2, 3]


def test_harness_filters_split_and_limit(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dataset = Path("qa.jsonl")
    dataset.write_text(
        "\n".join([
            json.dumps({"row_id": "a", "question": "A", "split": "in_corpus"}),
            json.dumps({"row_id": "b", "question": "B", "split": "held_out"}),
            json.dumps({"row_id": "c", "question": "C", "split": "held_out"}),
        ]),
        encoding="utf-8",
    )

    run_id = run("agentic", str(dataset), split="held_out", limit=1, fake_mode=True)
    run_path = tmp_path / "docs/results/runs" / f"{run_id}.jsonl"
    records = [json.loads(line) for line in run_path.read_text().splitlines()]

    assert [record["row_id"] for record in records] == ["b"]


def test_harness_rejects_invalid_arguments(tmp_path):
    dataset = tmp_path / "qa.jsonl"
    dataset.write_text("", encoding="utf-8")

    import pytest

    with pytest.raises(ValueError):
        run("invalid", str(dataset), fake_mode=True)


def test_baseline_harness_writes_records(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dataset = Path("qa.jsonl")
    dataset.write_text(
        json.dumps(
            {
                "row_id": "baseline",
                "question": "Explain binary search.",
                "help_mode": "explain",
                "split": "in_corpus",
            }
        ),
        encoding="utf-8",
    )

    run_id = run("baseline", str(dataset), limit=1, fake_mode=True)
    records = [
        json.loads(line)
        for line in (tmp_path / "docs/results/runs" / f"{run_id}.jsonl").read_text(
            encoding="utf-8"
        ).splitlines()
    ]

    assert len(records) == 1
    assert records[0]["graph"] == "baseline"
    assert records[0]["error"] == ""
    assert records[0]["retrieved"][0]["text"]
    assert records[0]["execution_mode"] == "scripted_fake"
    assert records[0]["help_mode"] == "explain"


def test_full_solution_auto_resume_uses_gate_choice_full(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dataset = Path("qa.jsonl")
    dataset.write_text(
        json.dumps(
            {
                "row_id": "full",
                "question": "Write the full solution for hash tables.",
                "help_mode": "full_solution",
                "split": "held_out",
            }
        ),
        encoding="utf-8",
    )

    run_id = run("agentic", str(dataset), limit=1, fake_mode=True)
    record = json.loads(
        (tmp_path / "docs/results/runs" / f"{run_id}.jsonl").read_text(encoding="utf-8")
    )

    assert "solution_gate: full solution confirmed" in record["trace"]


def test_provider_mode_uses_configured_dependencies_and_marks_provenance(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dataset = Path("qa.jsonl")
    dataset.write_text(
        json.dumps(
            {
                "row_id": "provider-mode",
                "question": "Explain hash tables.",
                "help_mode": "explain",
                "split": "held_out",
            }
        ),
        encoding="utf-8",
    )
    runtime = ScriptedFakeRuntime()
    monkeypatch.setattr(llm, "get_llm", runtime.get_llm)
    monkeypatch.setattr(store, "get_retriever", runtime.get_retriever)

    run_id = run("baseline", str(dataset))
    record = json.loads(
        (tmp_path / "docs/results/runs" / f"{run_id}.jsonl").read_text(encoding="utf-8")
    )

    assert record["execution_mode"] == "provider"
    assert record["error"] == ""
