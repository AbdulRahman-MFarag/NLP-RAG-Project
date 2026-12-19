"""Evaluation runner entry point."""

import argparse

from agentic_rag.evaluation.harness import run
from agentic_rag.evaluation.metrics import run_metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Run QA and path-level evaluation")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run a graph over a dataset")
    run_parser.add_argument("--graph", choices=["agentic", "baseline"], default="agentic")
    run_parser.add_argument("--dataset", default="data/eval/qa.jsonl")
    run_parser.add_argument("--split", choices=["in_corpus", "held_out"])
    run_parser.add_argument("--limit", type=int)

    metrics_parser = subparsers.add_parser("metrics", help="compute metrics for a run")
    metrics_parser.add_argument("run_id")

    args = parser.parse_args()
    if args.command == "run":
        run_id = run(args.graph, args.dataset, args.split, args.limit)
        print(run_id)
    elif args.command == "metrics":
        run_metrics(args.run_id)
        print("docs/results/metrics.json")


if __name__ == "__main__":
    main()