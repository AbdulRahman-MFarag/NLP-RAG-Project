"""LLM-based answer evaluation and human-label agreement."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from agentic_rag import llm
from agentic_rag.graph.nodes.check_code import check_code_node
from agentic_rag.graph.prompts.judge import JUDGE_PROMPT
from agentic_rag.graph.schemas import JudgeResult
from agentic_rag.tools.cpp_check import extract_cpp_blocks

MAX_HINT_CODE_LINES = 5
HUMAN_FIELDS = {
    "faithful": "human_faithful",
    "correct": "human_correct",
    "hint_useful": "human_hint_useful",
}


def _jsonl(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _hint_code_lines(answer: str) -> int:
    return max(
        (len(block.strip("\n").splitlines()) for block in extract_cpp_blocks(answer)),
        default=0,
    )


def _documents_text(record: dict[str, Any]) -> str:
    parts = []
    for rank, document in enumerate(record.get("retrieved") or [], start=1):
        text = document.get("text") or document.get("display_text")
        if text:
            parts.append(
                f"[{rank}] chunk_id={document.get('chunk_id', '')} "
                f"section={document.get('section', '')}\n{text}"
            )
    return "\n\n".join(parts) or "(retrieved document text unavailable)"


def judge_one(
    record: dict[str, Any],
    row: dict[str, Any],
    judge_model: Any | None = None,
    judge_runtime: str = "provider",
) -> dict[str, Any]:
    """Return one run record enriched with a validated JudgeResult and rule-based hint leak."""
    help_mode = record.get("help_mode") or row.get("help_mode")
    answer = record.get("answer") or ""
    hint = help_mode == "hint"
    reference = row.get("gold_solution") or row.get("gold_answer") or ""
    reference_kind = "gold_solution" if row.get("gold_solution") else "gold_answer"
    prompt = JUDGE_PROMPT.format(
        question=row.get("question", ""),
        help_mode=help_mode or "unknown",
        hint_level=record.get("turn") or record.get("hint_level") or 1,
        gold_reference=reference or "(no gold reference provided)",
        reference_kind=reference_kind,
        documents=_documents_text(record),
        answer=answer or "(empty answer)",
    )

    if record.get("error"):
        result = None
    else:
        retrieved = record.get("retrieved") or []
        if retrieved and any(not (item.get("text") or item.get("display_text")) for item in retrieved):
            raise ValueError(
                f"Run record {record.get('row_id')!r} has retrieved-document metadata without "
                "document text; rerun the 8.1 harness before judging faithfulness."
            )
        model = judge_model or llm.get_llm("judge")
        result = model.with_structured_output(JudgeResult).invoke(prompt)
        if not isinstance(result, JudgeResult):
            raise TypeError("Judge model returned an invalid structured result.")
        if hint and (
            not isinstance(result.hint_useful, bool)
            or not isinstance(result.hint_leaks, bool)
        ):
            raise ValueError(
                f"Judge returned missing hint labels for hint record {record.get('row_id')!r}."
            )

    judged = dict(record)
    judged["judge_runtime"] = judge_runtime
    code_check = judged.get("code_check")
    if help_mode == "full_solution" and not code_check and not record.get("error"):
        judged["code_check"] = check_code_node(
            {"help_mode": help_mode, "answer": answer}
        )["code_check"]
    if result is None:
        judged["judge"] = None
        judged["judge_metadata"] = {
            "reference_kind": reference_kind,
            "rule_hint_code_lines": 0,
        }
        return judged

    rule_lines = _hint_code_lines(answer) if hint else 0
    judgement = result.model_dump()
    if hint:
        judgement["hint_leaks"] = bool(judgement["hint_leaks"]) or rule_lines > MAX_HINT_CODE_LINES
    else:
        judgement["hint_useful"] = None
        judgement["hint_leaks"] = None
    judged["judge"] = judgement
    judged["judge_metadata"] = {
        "reference_kind": reference_kind,
        "rule_hint_code_lines": rule_lines,
    }
    return judged


def judge_records(
    records: list[dict[str, Any]],
    qa_rows: list[dict[str, Any]],
    judge_model: Any | None = None,
    judge_runtime: str = "provider",
) -> list[dict[str, Any]]:
    """Judge records by row_id; missing dataset rows are explicit errors, never silently skipped."""
    rows_by_id = {str(row.get("row_id", row.get("id", index))): row
                  for index, row in enumerate(qa_rows)}
    judged = []
    for record in records:
        row_id = str(record["row_id"])
        if row_id not in rows_by_id:
            raise KeyError(f"No QA dataset row found for run record {row_id!r}.")
        judged.append(judge_one(record, rows_by_id[row_id], judge_model, judge_runtime))
    return judged


def agreement(observed: Iterable[bool], predicted: Iterable[bool]) -> dict[str, float | int | None]:
    """Pairwise percent agreement and Cohen's kappa for two binary label sets."""
    observed = list(observed)
    predicted = list(predicted)
    if len(observed) != len(predicted):
        raise ValueError("Both label sequences must have the same number of observations.")
    pairs = list(zip(observed, predicted))
    if not pairs:
        return {"n": 0, "agreement": None, "kappa": None}

    observed_values = [value for value, _ in pairs]
    predicted_values = [value for _, value in pairs]
    observed_true = sum(observed_values) / len(pairs)
    predicted_true = sum(predicted_values) / len(pairs)
    expected = (
        observed_true * predicted_true
        + (1 - observed_true) * (1 - predicted_true)
    )
    actual = sum(left == right for left, right in pairs) / len(pairs)
    kappa = (actual - expected) / (1 - expected) if expected < 1 else None
    return {"n": len(pairs), "agreement": actual, "kappa": kappa}


def human_label_validation(
    judged_records: list[dict[str, Any]],
    labels: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare judge labels with each available human; accepts adjudicated legacy fields too."""
    row_ids = [str(label.get("row_id", "")) for label in labels]
    if len(row_ids) != len(set(row_ids)):
        raise ValueError("Human label file must contain at most one row per row_id.")
    judged_by_id = {}
    for record in judged_records:
        judged_by_id.setdefault(str(record["row_id"]), record)
    output: dict[str, Any] = {}
    for field, legacy_key in HUMAN_FIELDS.items():
        comparisons: dict[str, list[tuple[bool, bool]]] = {}
        for label in labels:
            row_id = str(label.get("row_id", ""))
            record = judged_by_id.get(row_id)
            judge_result = record.get("judge") if record else None
            if not isinstance(judge_result, dict) or not isinstance(judge_result.get(field), bool):
                continue
            reviewers = label.get("reviewers")
            if isinstance(reviewers, dict):
                for reviewer, values in reviewers.items():
                    human_value = values.get(field) if isinstance(values, dict) else None
                    if isinstance(human_value, bool):
                        comparisons.setdefault(str(reviewer), []).append(
                            (human_value, judge_result[field])
                        )
            human_value = label.get(legacy_key)
            if isinstance(human_value, bool):
                comparisons.setdefault("adjudicated", []).append((human_value, judge_result[field]))
        output[field] = {
            reviewer: agreement((pair[0] for pair in pairs), (pair[1] for pair in pairs))
            for reviewer, pairs in sorted(comparisons.items())
        }
    return output


def judge_run(
    run_id: str,
    dataset: str | Path = "data/eval/qa.jsonl",
    runs_dir: str | Path = "docs/results/runs",
    judge_model: Any | None = None,
    fake_mode: bool = False,
) -> Path:
    """Judge one saved run and write a sibling `<run_id>.judged.jsonl` file."""
    runs_dir = Path(runs_dir)
    records = _jsonl(runs_dir / f"{run_id}.jsonl")
    if fake_mode and judge_model is None:
        from agentic_rag.api.fake import ScriptedFakeRuntime

        judge_model = ScriptedFakeRuntime().get_llm("judge")
    judged = judge_records(
        records,
        _jsonl(dataset),
        judge_model,
        "scripted_fake" if fake_mode else "provider",
    )
    output = runs_dir / f"{run_id}.judged.jsonl"
    output.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in judged),
        encoding="utf-8",
    )
    return output
