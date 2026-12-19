"""`agentic-rag-eval`: the evaluation command line.

    agentic-rag-eval run --graph agentic ...     # 8.1: run a graph over a dataset, prints the run id
    agentic-rag-eval routes                      # 8.2: router node over data/eval/router.jsonl
    agentic-rag-eval metrics <run_id>            # 8.2: metrics.json + figures for one run
    agentic-rag-eval metrics --router-run <id>   # 8.2: routing metrics alone (no harness run needed)
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from agentic_rag.evaluation import figures, metrics
from agentic_rag.evaluation.harness import run
from agentic_rag.evaluation.judge import judge_run
from agentic_rag.evaluation.results import render_results_report

REPO_ROOT = Path(__file__).resolve().parents[3]
RESULTS_DIR = REPO_ROOT / "docs" / "results"
RUNS_DIR = RESULTS_DIR / "runs"
EVAL_DIR = REPO_ROOT / "data" / "eval"


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def route_rows(rows: list[dict]) -> list[dict]:
    """Run the router node on every row; one prediction per row id."""
    from agentic_rag.graph.nodes.router import router_node  # imported late: it builds an LLM client

    predictions = []
    for index, row in enumerate(rows):
        row_id = metrics.row_key(row, index)
        result = router_node({"question": row["question"]})
        predictions.append({"id": row_id, "route": result["route"], "help_mode": result["help_mode"]})
        print(f"{row_id}: {result['trace'][0]}", flush=True)
    return predictions


def command_run(arguments: argparse.Namespace) -> None:
    print(
        run(
            arguments.graph,
            arguments.dataset,
            arguments.split,
            arguments.limit,
            fake_mode=arguments.fake,
        )
    )


def command_routes(arguments: argparse.Namespace) -> None:
    rows = read_jsonl(Path(arguments.dataset))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = RUNS_DIR / f"router-{stamp}.jsonl"
    write_jsonl(output, route_rows(rows))
    print(f"Wrote {output.relative_to(REPO_ROOT)}; pass --router-run {output.stem} to `metrics`.")


def command_metrics(arguments: argparse.Namespace) -> None:
    if not arguments.run_id and not arguments.router_run:
        raise SystemExit("Give a run id, --router-run, or both.")
    records = read_jsonl(RUNS_DIR / f"{arguments.run_id}.jsonl") if arguments.run_id else []
    qa_rows = read_jsonl(Path(arguments.dataset)) if records else []
    router_rows = router_predictions = None
    if arguments.router_run:
        router_rows = read_jsonl(Path(arguments.router_dataset))
        router_predictions = {p["id"]: p for p in read_jsonl(RUNS_DIR / f"{arguments.router_run}.jsonl")}
    result = metrics.compute_metrics(records, qa_rows, router_rows, router_predictions, k=arguments.k)

    out_dir = Path(arguments.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if records and any(
        path.get("node_mean_ms")
        for path in result["latency"]["all"]["paths"].values()
    ):
        figures.latency_breakdown_png(
            result["latency"]["all"]["paths"],
            out_dir / "figures" / "latency_by_stage.png",
        )
    if "routing" in result:
        figures.confusion_matrix_png(result["routing"]["confusion"], out_dir / "figures" / "router_confusion.png")
    sources = ", ".join(filter(None, [arguments.run_id, arguments.router_run]))
    print(f"Wrote {out_dir / 'metrics.json'} and figures from {sources}")


def command_judge(arguments: argparse.Namespace) -> None:
    output = judge_run(
        arguments.run_id,
        dataset=arguments.dataset,
        runs_dir=arguments.runs_dir,
        fake_mode=arguments.fake,
    )
    print(f"Wrote {output}")


def _read_or_judge_run(
    run_id: str,
    graph: str,
    dataset: str,
    runs_dir: Path,
    fake_mode: bool,
    force_judge: bool,
) -> list[dict]:
    judged_path = runs_dir / f"{run_id}.judged.jsonl"
    if force_judge or not judged_path.is_file():
        judge_run(
            run_id,
            dataset=dataset,
            runs_dir=runs_dir,
            fake_mode=fake_mode,
        )
    records = read_jsonl(judged_path)
    if not records:
        raise ValueError(f"Run {run_id!r} contains no records.")
    if any(record.get("graph") != graph for record in records):
        raise ValueError(f"Run {run_id!r} is not a {graph!r} graph run.")
    return records


def command_report(arguments: argparse.Namespace) -> None:
    runs_dir = Path(arguments.runs_dir)
    qa_rows = read_jsonl(Path(arguments.dataset))
    agentic_records = _read_or_judge_run(
        arguments.agentic_run,
        "agentic",
        arguments.dataset,
        runs_dir,
        arguments.fake_judge,
        arguments.force_judge,
    )
    baseline_records = _read_or_judge_run(
        arguments.baseline_run,
        "baseline",
        arguments.dataset,
        runs_dir,
        arguments.fake_judge,
        arguments.force_judge,
    )
    labels_path = Path(arguments.labels)
    labels = read_jsonl(labels_path) if labels_path.is_file() else []
    metrics_path = Path(arguments.metrics)
    metrics_json = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.is_file() else None
    output = Path(arguments.out)
    report = render_results_report(
        agentic_records,
        baseline_records,
        qa_rows,
        labels=labels,
        metrics_json=metrics_json,
        results_dir=output.parent,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(f"Wrote {output}")


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="agentic-rag-eval", description="Run QA and path-level evaluation")
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="run a graph over a dataset (stage 8.1)")
    run_parser.add_argument("--graph", choices=["agentic", "baseline"], default="agentic")
    run_parser.add_argument("--dataset", default="data/eval/qa.jsonl")
    run_parser.add_argument("--split", choices=["in_corpus", "held_out"])
    run_parser.add_argument("--limit", type=int)
    run_parser.add_argument(
        "--fake",
        action="store_true",
        help="use scripted dependencies for CI; not quality evidence",
    )
    run_parser.set_defaults(handler=command_run)

    routes = commands.add_parser("routes", help="run the router node over router.jsonl (stage 8.2)")
    routes.add_argument("--dataset", default=str(EVAL_DIR / "router.jsonl"))
    routes.set_defaults(handler=command_routes)

    metric = commands.add_parser("metrics", help="compute metrics.json and figures (stage 8.2)")
    metric.add_argument("run_id", nargs="?", help="docs/results/runs/<run_id>.jsonl (from `run`)")
    metric.add_argument("--dataset", default=str(EVAL_DIR / "qa.jsonl"))
    metric.add_argument("--router-run", help="predictions written by `routes`, e.g. router-20261219T120000Z")
    metric.add_argument("--router-dataset", default=str(EVAL_DIR / "router.jsonl"))
    metric.add_argument("--k", type=int, default=4, help="cut-off for hit@k and recall@k")
    metric.add_argument("--out", default=str(RESULTS_DIR))
    metric.set_defaults(handler=command_metrics)

    judge_parser = commands.add_parser("judge", help="judge answers in one saved run (stage 8.3)")
    judge_parser.add_argument("run_id")
    judge_parser.add_argument("--dataset", default=str(EVAL_DIR / "qa.jsonl"))
    judge_parser.add_argument("--runs-dir", default=str(RUNS_DIR))
    judge_parser.add_argument(
        "--fake",
        action="store_true",
        help="use the scripted judge for pipeline tests; not quality evidence",
    )
    judge_parser.set_defaults(handler=command_judge)

    report = commands.add_parser("report", help="write the agentic-vs-baseline report (stage 8.3)")
    report.add_argument("--agentic-run", required=True)
    report.add_argument("--baseline-run", required=True)
    report.add_argument("--dataset", default=str(EVAL_DIR / "qa.jsonl"))
    report.add_argument("--runs-dir", default=str(RUNS_DIR))
    report.add_argument("--labels", default=str(EVAL_DIR / "judge_labels.jsonl"))
    report.add_argument("--metrics", default=str(RESULTS_DIR / "metrics.json"))
    report.add_argument("--out", default=str(RESULTS_DIR / "RESULTS.md"))
    report.add_argument(
        "--fake-judge",
        action="store_true",
        help="use scripted judgments for pipeline tests; not quality evidence",
    )
    report.add_argument(
        "--force-judge",
        action="store_true",
        help="overwrite any existing judged run sidecars",
    )
    report.set_defaults(handler=command_report)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    arguments = parse_arguments(argv if argv is not None else sys.argv[1:])
    arguments.handler(arguments)


if __name__ == "__main__":
    main()
