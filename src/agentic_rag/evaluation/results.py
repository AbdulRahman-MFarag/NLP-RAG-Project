"""Task-quality metrics, bootstrap comparisons, and the final evaluation report."""

import random
import re
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from agentic_rag.evaluation.judge import human_label_validation
from agentic_rag.evaluation.metrics import percentile
from agentic_rag.tools.cpp_check import extract_cpp_blocks

SPLITS = ("in_corpus", "held_out", "all")
METRIC_DIRECTIONS = {
    "faithfulness": "higher",
    "relevance": "higher",
    "correctness": "higher",
    "hint_usefulness": "higher",
    "hint_usefulness_level_1": "higher",
    "hint_usefulness_level_2": "higher",
    "hint_usefulness_level_3": "higher",
    "hint_leak_rate": "lower",
    "compile_rate": "higher",
    "unanswerable_handling": "higher",
}
_NOT_FOUND = re.compile(r"\b(not found|could(?:n't| not) find|no supporting material)\b", re.I)


def _row_id(row: dict[str, Any], index: int) -> str:
    return str(row.get("row_id", row.get("id", index)))


def _is_unanswerable(row: dict[str, Any]) -> bool:
    return not row.get("source_ids") and bool(row.get("gold_answer"))


def _hint_code_lines(answer: str) -> int:
    return max(
        (len(block.strip("\n").splitlines()) for block in extract_cpp_blocks(answer)),
        default=0,
    )


def metric_samples(
    records: list[dict[str, Any]],
    qa_rows: list[dict[str, Any]],
) -> dict[str, dict[str, dict[str, list[float]]]]:
    """Return per-graph, per-split binary samples for each report metric."""
    rows = {_row_id(row, index): row for index, row in enumerate(qa_rows)}
    samples: dict[str, dict[str, dict[str, list[float]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )

    for record in records:
        row = rows.get(str(record.get("row_id", "")))
        if row is None:
            raise KeyError(f"No QA dataset row found for run record {record.get('row_id')!r}.")
        graph = record.get("graph")
        if graph not in {"agentic", "baseline"}:
            raise ValueError(f"Unknown graph in run record: {graph!r}.")
        split = record.get("split") or row.get("split")
        if split not in {"in_corpus", "held_out"}:
            continue
        judge = record.get("judge")
        judge = judge if isinstance(judge, dict) else {}
        help_mode = record.get("help_mode") or row.get("help_mode")
        groups = (split, "all")

        for metric, field in (
            ("faithfulness", "faithful"),
            ("relevance", "relevant"),
            ("correctness", "correct"),
        ):
            value = judge.get(field)
            if isinstance(value, bool):
                for group in groups:
                    samples[graph][group][metric].append(float(value))

        if help_mode == "hint":
            leak = judge.get("hint_leaks")
            answer_grade = record.get("answer_grade") or {}
            if not isinstance(leak, bool) and isinstance(answer_grade, dict):
                leak = answer_grade.get("leak")
            rule_lines = (record.get("judge_metadata") or {}).get("rule_hint_code_lines", 0)
            rule_leak = rule_lines > 5 or _hint_code_lines(record.get("answer", "")) > 5
            if isinstance(leak, bool) or rule_leak:
                hint_useful = judge.get("hint_useful")
                for group in groups:
                    samples[graph][group]["hint_leak_rate"].append(
                        float(rule_leak or bool(leak))
                    )
                    if isinstance(hint_useful, bool):
                        samples[graph][group]["hint_usefulness"].append(float(hint_useful))
                        level = record.get("turn") or record.get("hint_level") or 1
                        if level in (1, 2, 3):
                            samples[graph][group][
                                f"hint_usefulness_level_{level}"
                            ].append(float(hint_useful))

        if help_mode == "full_solution":
            code_check = record.get("code_check") or {}
            if (
                isinstance(code_check, dict)
                and code_check.get("ran")
                and isinstance(code_check.get("ok"), bool)
            ):
                for group in groups:
                    samples[graph][group]["compile_rate"].append(
                        float(code_check["ok"])
                    )

        if _is_unanswerable(row):
            answer = record.get("answer") or ""
            handled = bool(record.get("low_confidence")) or bool(_NOT_FOUND.search(answer))
            for group in groups:
                samples[graph][group]["unanswerable_handling"].append(float(handled))

    return {
        graph: {split: dict(metrics) for split, metrics in by_split.items()}
        for graph, by_split in samples.items()
    }


def bootstrap_interval(
    values: Iterable[float],
    resamples: int = 1000,
    confidence: float = 0.95,
    seed: int = 8301,
) -> dict[str, float | int | None]:
    """Mean and percentile bootstrap confidence interval, deterministic for a fixed seed."""
    values = list(values)
    if not values:
        return {"n": 0, "mean": None, "lower": None, "upper": None}
    if resamples < 1:
        raise ValueError("resamples must be positive.")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1.")

    rng = random.Random(seed)
    bootstrap_means = [
        sum(rng.choice(values) for _ in values) / len(values)
        for _ in range(resamples)
    ]
    tail_percent = (1 - confidence) * 50
    return {
        "n": len(values),
        "mean": sum(values) / len(values),
        "lower": percentile(bootstrap_means, tail_percent),
        "upper": percentile(bootstrap_means, 100 - tail_percent),
    }


def compare_metrics(
    records: list[dict[str, Any]],
    qa_rows: list[dict[str, Any]],
    resamples: int = 1000,
    seed: int = 8301,
) -> dict[str, Any]:
    samples = metric_samples(records, qa_rows)
    result: dict[str, Any] = {}
    for split in SPLITS:
        result[split] = {}
        for metric in METRIC_DIRECTIONS:
            result[split][metric] = {
                graph: bootstrap_interval(
                    samples.get(graph, {}).get(split, {}).get(metric, []),
                    resamples=resamples,
                    seed=seed + SPLITS.index(split) * 100 + list(METRIC_DIRECTIONS).index(metric),
                )
                for graph in ("agentic", "baseline")
            }
    return result


def _format_estimate(value: dict[str, Any] | None, bold: bool = False) -> str:
    if not value or value.get("mean") is None:
        return "—"
    text = (
        f"{value['mean']:.1%} "
        f"[{value['lower']:.1%}, {value['upper']:.1%}] (n={value['n']})"
    )
    return f"**{text}**" if bold else text


def _intervals_disjoint(left: dict[str, Any], right: dict[str, Any], direction: str) -> bool:
    if left.get("mean") is None or right.get("mean") is None:
        return False
    if direction == "higher":
        return left["mean"] > right["mean"] and left["lower"] > right["upper"]
    return left["mean"] < right["mean"] and left["upper"] < right["lower"]


def _human_label_summary(labels: list[dict[str, Any]], qa_rows: list[dict[str, Any]]) -> tuple[int, int]:
    rows = {_row_id(row, index): row for index, row in enumerate(qa_rows)}
    unique_ids = {str(label.get("row_id", "")) for label in labels if label.get("row_id")}
    hint_ids = {
        row_id
        for row_id in unique_ids
        if row_id in rows and rows[row_id].get("help_mode") == "hint"
    }
    return len(unique_ids), len(hint_ids)


def _reviewer_row_sets(
    labels: list[dict[str, Any]],
) -> dict[str, set[str]]:
    by_reviewer: dict[str, set[str]] = defaultdict(set)
    for label in labels:
        row_id = str(label.get("row_id", ""))
        reviewers = label.get("reviewers")
        if not row_id or not isinstance(reviewers, dict):
            continue
        for reviewer, values in reviewers.items():
            if isinstance(values, dict) and any(
                isinstance(values.get(field), bool)
                for field in ("faithful", "correct", "hint_useful")
            ):
                by_reviewer[str(reviewer)].add(row_id)
    return dict(by_reviewer)


def _reviewer_label_counts(
    labels: list[dict[str, Any]],
    qa_rows: list[dict[str, Any]],
) -> dict[str, tuple[int, int]]:
    rows = {_row_id(row, index): row for index, row in enumerate(qa_rows)}
    by_reviewer = _reviewer_row_sets(labels)
    return {
        reviewer: (
            len(row_ids),
            sum(
                1
                for row_id in row_ids
                if row_id in rows and rows[row_id].get("help_mode") == "hint"
            ),
        )
        for reviewer, row_ids in sorted(by_reviewer.items())
    }


def _figure_links(results_dir: Path) -> list[str]:
    figures_dir = results_dir / "figures"
    links = []
    for filename, title in (
        ("router_confusion.png", "Router confusion matrix"),
        ("latency_by_stage.png", "Latency by pipeline stage"),
    ):
        if (figures_dir / filename).is_file():
            links.append(f"![{title}](figures/{filename})")
    return links


def _format_metric(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def _append_stage_82_metrics(lines: list[str], metrics_json: dict[str, Any] | None) -> None:
    if not metrics_json:
        lines.append("No 8.2 metrics JSON was supplied.")
        return

    routing = metrics_json.get("routing")
    if isinstance(routing, dict):
        lines.extend(
            [
                f"Router metrics (`n={routing.get('n', 0)}`): "
                f"route accuracy {_format_metric(routing.get('route_accuracy'))}, "
                f"help-mode accuracy {_format_metric(routing.get('help_mode_accuracy'))}, "
                f"macro-F1 {_format_metric(routing.get('macro_f1'))}, "
                f"borderline accuracy {_format_metric(routing.get('borderline_accuracy'))}.",
                "",
            ]
        )

    retrieval = metrics_json.get("retrieval")
    if isinstance(retrieval, dict):
        lines.extend(
            [
                "| Split | Retrieval rows | Hit@k | Recall@k | MRR | Context precision | Hint solution leak |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for split, result in retrieval.items():
            lines.append(
                f"| {split} | {result.get('n', 0)} | "
                f"{_format_metric(next((v for k, v in result.items() if k.startswith('hit@')), None))} | "
                f"{_format_metric(next((v for k, v in result.items() if k.startswith('recall@')), None))} | "
                f"{_format_metric(result.get('mrr'))} | "
                f"{_format_metric(result.get('context_precision'))} | "
                f"{_format_metric(result.get('solution_leak_in_retrieval'))} |"
            )
        lines.append("")

    loops = metrics_json.get("loops")
    if isinstance(loops, dict):
        lines.extend(
            [
                "| Split | Rows | Retry distribution | Fixed on retry |",
                "|---|---:|---|---:|",
            ]
        )
        for split, result in loops.items():
            distribution = ", ".join(
                f"{key}: {value}" for key, value in (result.get("retries") or {}).items()
            )
            lines.append(
                f"| {split} | {result.get('n', 0)} | {distribution or '—'} | "
                f"{_format_metric(result.get('fixed_on_retry'))} |"
            )
        lines.append("")

    latency = metrics_json.get("latency")
    if isinstance(latency, dict):
        lines.extend(
            [
                "| Split | Path | Rows | p50 ms | p95 ms | Cost per row (USD) |",
                "|---|---|---:|---:|---:|---:|",
            ]
        )
        for split, split_metrics in latency.items():
            for path, result in (split_metrics.get("paths") or {}).items():
                lines.append(
                    f"| {split} | {path} | {result.get('n', 0)} | "
                    f"{_format_metric(result.get('p50_ms'))} | "
                    f"{_format_metric(result.get('p95_ms'))} | "
                    f"{_format_metric(result.get('cost_mean_usd'))} |"
                )
        lines.append("")

    if not any(key in metrics_json for key in ("routing", "retrieval", "loops", "latency")):
        lines.append("The supplied metrics file contains no stage 8.2 sections.")


def render_results_report(
    agentic_records: list[dict[str, Any]],
    baseline_records: list[dict[str, Any]],
    qa_rows: list[dict[str, Any]],
    labels: list[dict[str, Any]] | None = None,
    metrics_json: dict[str, Any] | None = None,
    results_dir: str | Path = "docs/results",
) -> str:
    """Render a report with explicit unavailable markers rather than invented measurements."""
    labels = labels or []
    all_records = [*agentic_records, *baseline_records]
    comparison = compare_metrics(all_records, qa_rows)
    judged = [record for record in agentic_records if isinstance(record.get("judge"), dict)]
    calibration = human_label_validation(judged, labels)
    label_count, hint_label_count = _human_label_summary(labels, qa_rows)
    reviewer_rows = _reviewer_row_sets(labels)
    reviewer_counts = _reviewer_label_counts(labels, qa_rows)
    shared_row_ids = (
        set.intersection(*reviewer_rows.values()) if len(reviewer_rows) >= 2 else set()
    )
    rows_by_id = {_row_id(row, index): row for index, row in enumerate(qa_rows)}
    shared_hint_count = sum(
        1
        for row_id in shared_row_ids
        if row_id in rows_by_id and rows_by_id[row_id].get("help_mode") == "hint"
    )

    lines = [
        "# Evaluation results",
        "",
        "> Confidence intervals are percentile-bootstrap 95% CIs from 1,000 resamples. "
        "Unavailable evidence is shown as `—`; scripted fake runs are integration checks, "
        "not model-quality measurements.",
        "",
        "## Held-out headline comparison",
        "",
        "| Metric | Agentic mean [95% CI] | Baseline mean [95% CI] |",
        "|---|---:|---:|",
    ]
    headline = (
        ("Hint usefulness", "hint_usefulness"),
        ("Hint-leak rate", "hint_leak_rate"),
        ("Full-solution compile rate", "compile_rate"),
        ("Faithfulness", "faithfulness"),
    )
    for label, metric in headline:
        values = comparison["held_out"][metric]
        agentic = values["agentic"]
        baseline = values["baseline"]
        direction = METRIC_DIRECTIONS[metric]
        bold_agentic = _intervals_disjoint(agentic, baseline, direction)
        bold_baseline = _intervals_disjoint(baseline, agentic, direction)
        lines.append(
            f"| {label} | {_format_estimate(agentic, bold_agentic)} | "
            f"{_format_estimate(baseline, bold_baseline)} |"
        )

    lines.extend(["", "## Task metrics by split", ""])
    lines.extend(
        [
            "| Split | Metric | Agentic mean [95% CI] | Baseline mean [95% CI] |",
            "|---|---|---:|---:|",
        ]
    )
    for split in SPLITS:
        for metric, values in comparison[split].items():
            agentic = values["agentic"]
            baseline = values["baseline"]
            direction = METRIC_DIRECTIONS[metric]
            bold_agentic = _intervals_disjoint(agentic, baseline, direction)
            bold_baseline = _intervals_disjoint(baseline, agentic, direction)
            lines.append(
                f"| {split} | {metric.replace('_', ' ')} | "
                f"{_format_estimate(agentic, bold_agentic)} | "
                f"{_format_estimate(baseline, bold_baseline)} |"
            )

    lines.extend(["", "## Hint usefulness by ladder level", ""])
    lines.extend(
        [
            "| Split | Level | Agentic mean [95% CI] | Baseline mean [95% CI] |",
            "|---|---:|---:|---:|",
        ]
    )
    for split in SPLITS:
        for level in (1, 2, 3):
            metric = f"hint_usefulness_level_{level}"
            values = comparison[split][metric]
            agentic = values["agentic"]
            baseline = values["baseline"]
            bold_agentic = _intervals_disjoint(agentic, baseline, "higher")
            bold_baseline = _intervals_disjoint(baseline, agentic, "higher")
            lines.append(
                f"| {split} | {level} | "
                f"{_format_estimate(agentic, bold_agentic)} | "
                f"{_format_estimate(baseline, bold_baseline)} |"
            )

    lines.extend(["", "## Human validation of the judge", ""])
    lines.append(f"- Labelled response rows: {label_count}/30 required.")
    lines.append(f"- Hint rows labelled: {hint_label_count}/10 required.")
    lines.append(
        f"- Rows labelled by every reviewer: {len(shared_row_ids)}/30; "
        f"shared hint rows: {shared_hint_count}/10."
    )
    for reviewer, (reviewed, hints) in reviewer_counts.items():
        lines.append(f"- {reviewer}: {reviewed}/30 rows, including {hints}/10 hint rows.")
    if (
        label_count < 30
        or hint_label_count < 10
        or len(reviewer_counts) < 2
        or len(shared_row_ids) < 30
        or shared_hint_count < 10
        or any(rows < 30 or hints < 10 for rows, hints in reviewer_counts.values())
    ):
        lines.append(
            "- Calibration is incomplete; no judge reliability claim should be made until "
            "30 rows (including at least 10 hints) are labelled by both reviewers."
        )
    lines.extend(
        [
            "",
            "| Dimension | Reviewer | n | Agreement | Cohen's κ |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for field in ("faithful", "correct", "hint_useful"):
        reviewer_results = calibration.get(field, {})
        if not reviewer_results:
            lines.append(f"| {field} | — | 0 | — | — |")
        for reviewer, result in reviewer_results.items():
            agreement = result["agreement"]
            kappa = result["kappa"]
            agreement_text = f"{agreement:.1%}" if agreement is not None else "—"
            kappa_text = f"{kappa:.3f}" if kappa is not None else "—"
            lines.append(f"| {field} | {reviewer} | {result['n']} | {agreement_text} | {kappa_text} |")

    lines.extend(["", "## In-corpus versus held-out generalization", ""])
    for metric in ("faithfulness", "correctness", "hint_usefulness"):
        in_value = comparison["in_corpus"][metric]["agentic"].get("mean")
        held_value = comparison["held_out"][metric]["agentic"].get("mean")
        if in_value is None or held_value is None:
            lines.append(f"- {metric.replace('_', ' ')}: unavailable until judged runs exist.")
        else:
            lines.append(
                f"- {metric.replace('_', ' ')}: in-corpus {in_value:.1%}; "
                f"held-out {held_value:.1%}; gap {in_value - held_value:+.1%}."
            )

    lines.extend(["", "## Example traces", ""])
    preferred = [
        ("Hint", lambda row: row.get("help_mode") == "hint"),
        ("Full solution", lambda row: row.get("help_mode") == "full_solution"),
        ("Unanswerable", _is_unanswerable),
    ]
    used = set()
    for title, predicate in preferred:
        record = next(
            (
                item for item in agentic_records
                if item.get("row_id") not in used
                and item.get("row_id") in rows_by_id
                and predicate(rows_by_id[item["row_id"]])
            ),
            None,
        )
        if record is None:
            lines.extend([f"### {title}", "", "No matching agentic run record is available.", ""])
            continue
        used.add(record["row_id"])
        lines.extend(
            [
                f"### {title}: `{record['row_id']}`",
                "",
                f"- Answer: {(record.get('answer') or '(empty)').replace(chr(10), ' ')}",
                f"- Judge: `{record.get('judge') or 'not run'}`",
                f"- Trace: {' → '.join(record.get('trace') or []) or '(no trace recorded)'}",
                "",
            ]
        )

    lines.extend(["## 8.2 metrics and figures", ""])
    _append_stage_82_metrics(lines, metrics_json)
    lines.extend(_figure_links(Path(results_dir)) or ["No generated 8.2 figure files are available."])

    lines.extend(["", "## Run provenance and limitations", ""])
    for graph, records in (("agentic", agentic_records), ("baseline", baseline_records)):
        run_ids = sorted({str(record.get("run_id")) for record in records if record.get("run_id")})
        modes = sorted({str(record.get("execution_mode")) for record in records})
        judge_modes = sorted(
            {str(record.get("judge_runtime")) for record in records if record.get("judge_runtime")}
        )
        lines.append(
            f"- {graph}: run IDs `{', '.join(run_ids) or 'none'}`; "
            f"execution mode `{', '.join(modes) or 'unknown'}`; "
            f"judge mode `{', '.join(judge_modes) or 'unknown'}`; rows {len(records)}."
        )
    if any("scripted_fake" in (record.get("execution_mode") or "") for record in all_records):
        lines.append(
            "- Scripted fake records validate the run/metrics/report pipeline only; rerun with "
            "the real graph, index and provider before citing quality numbers."
        )
    if any(record.get("judge_runtime") == "scripted_fake" for record in all_records):
        lines.append(
            "- Scripted fake judge labels validate report generation only; they are not "
            "evidence of answer quality or judge reliability."
        )
    if metrics_json:
        run_id = metrics_json.get("run_id") or "router-only"
        lines.append(f"- 8.2 metrics file was available (run `{run_id}`).")
    if not any(row.get("gold_solution") for row in qa_rows):
        lines.append(
            "- The QA dataset has no `gold_solution` fields; hint usefulness currently uses "
            "`gold_answer` as a reference. Add verified full solutions before treating it as "
            "the planned gold-solution evaluation."
        )
    if not labels:
        lines.append("- `data/eval/judge_labels.jsonl` is absent or empty; human calibration is pending.")

    return "\n".join(lines).rstrip() + "\n"
