import pytest

from agentic_rag.evaluation.judge import agreement, judge_one, judge_records
from agentic_rag.graph.schemas import JudgeResult


class RecordingJudge:
    def __init__(self, result):
        self.result = result
        self.prompt = ""

    def with_structured_output(self, schema):
        assert schema is JudgeResult
        return self

    def invoke(self, prompt):
        self.prompt = prompt
        return self.result


def _record(answer="A useful approach is to use a hash map.", help_mode="hint"):
    return {
        "row_id": "qa-1",
        "graph": "agentic",
        "help_mode": help_mode,
        "answer": answer,
        "retrieved": [
            {
                "chunk_id": "hash-1",
                "section": "body",
                "text": "A hash map stores keys and values for quick lookup.",
            }
        ],
        "code_check": {},
        "answer_grade": {},
    }


def _row(help_mode="hint"):
    return {
        "row_id": "qa-1",
        "question": "Give me a hint for two sum.",
        "help_mode": help_mode,
        "gold_answer": "Use a hash map of previously seen values.",
        "split": "held_out",
    }


def test_judge_uses_question_reference_and_retrieved_text_and_rule_leak_check():
    model = RecordingJudge(
        JudgeResult(
            faithful=True,
            relevant=True,
            correct=True,
            hint_useful=True,
            hint_leaks=False,
            reason="The answer matches the evidence and suggests a relevant approach.",
        )
    )
    answer = "```cpp\n" + "\n".join(f"int x{i} = {i};" for i in range(6)) + "\n```"

    judged = judge_one(_record(answer), _row(), model)

    assert "Give me a hint for two sum." in model.prompt
    assert "Use a hash map of previously seen values." in model.prompt
    assert "A hash map stores keys and values" in model.prompt
    assert judged["judge"]["hint_leaks"] is True
    assert judged["judge_metadata"]["rule_hint_code_lines"] == 6
    assert judged["judge_runtime"] == "provider"


def test_non_hint_judgment_has_no_hint_only_labels():
    model = RecordingJudge(
        JudgeResult(
            faithful=True,
            relevant=True,
            correct=True,
            hint_useful=True,
            hint_leaks=False,
            reason="Correct and supported.",
        )
    )

    judged = judge_one(_record(help_mode="explain"), _row(help_mode="explain"), model)

    assert judged["judge"]["hint_useful"] is None
    assert judged["judge"]["hint_leaks"] is None


def test_judge_requires_retrieved_document_text_for_faithfulness():
    record = _record()
    record["retrieved"] = [{"chunk_id": "opaque"}]
    with pytest.raises(ValueError, match="rerun the 8.1 harness"):
        judge_one(record, _row(), RecordingJudge(None))


def test_full_solution_judger_runs_syntax_check_for_baseline_records(monkeypatch):
    from agentic_rag.graph.nodes import check_code

    monkeypatch.setattr(
        check_code,
        "syntax_check",
        lambda code: {"ran": True, "ok": True, "errors": "", "blocks": 1},
    )
    model = RecordingJudge(
        JudgeResult(
            faithful=True,
            relevant=True,
            correct=True,
            reason="Supported and correct.",
        )
    )
    record = _record(
        answer="```cpp\nint main() { return 0; }\n```",
        help_mode="full_solution",
    )
    record["code_check"] = {}

    judged = judge_one(record, _row(help_mode="full_solution"), model)

    assert judged["code_check"] == {"ran": True, "ok": True, "errors": "", "blocks": 1}


def test_judge_records_requires_matching_dataset_row():
    with pytest.raises(KeyError, match="No QA dataset row"):
        judge_records([_record()], [], RecordingJudge(None))


def test_agreement_reports_percent_and_kappa_and_handles_empty_or_constant_sets():
    result = agreement([True, True, False, False], [True, False, False, False])

    assert result == {"n": 4, "agreement": 0.75, "kappa": 0.5}
    assert agreement([], []) == {"n": 0, "agreement": None, "kappa": None}
    assert agreement([True, True], [True, True])["kappa"] is None
    with pytest.raises(ValueError, match="same number"):
        agreement([True], [])


def test_human_validation_compares_each_reviewer_separately():
    from agentic_rag.evaluation.judge import human_label_validation

    judged = [
        {
            "row_id": "qa-1",
            "judge": {
                "faithful": True,
                "correct": False,
                "hint_useful": True,
            },
        }
    ]
    labels = [
        {
            "row_id": "qa-1",
            "reviewers": {
                "reviewer_a": {"faithful": True, "correct": True, "hint_useful": True},
                "reviewer_b": {"faithful": False, "correct": False, "hint_useful": False},
            },
        }
    ]

    result = human_label_validation(judged, labels)

    assert result["faithful"]["reviewer_a"]["agreement"] == 1.0
    assert result["faithful"]["reviewer_b"]["agreement"] == 0.0
    assert result["correct"]["reviewer_a"]["agreement"] == 0.0
    with pytest.raises(ValueError, match="at most one row"):
        human_label_validation(judged, [{"row_id": "qa-1"}, {"row_id": "qa-1"}])
