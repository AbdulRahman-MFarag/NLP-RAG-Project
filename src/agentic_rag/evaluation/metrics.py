"""Evaluation metrics helpers."""

from collections.abc import Iterable


def exact_match(prediction: str, reference: str) -> float:
    return float(" ".join(prediction.lower().split()) == " ".join(reference.lower().split()))


def accuracy(predictions: Iterable[str | None], references: Iterable[str | None]) -> float:
    pairs = list(zip(predictions, references))
    return sum(predicted == expected for predicted, expected in pairs) / len(pairs) if pairs else 0.0


def macro_f1(predictions: Iterable[str | None], references: Iterable[str | None]) -> float:
    pairs = list(zip(predictions, references))
    labels = {value for pair in pairs for value in pair if value is not None}
    scores = []
    for label in labels:
        tp = sum(p == label and r == label for p, r in pairs)
        fp = sum(p == label and r != label for p, r in pairs)
        fn = sum(p != label and r == label for p, r in pairs)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return sum(scores) / len(scores) if scores else 0.0


def borderline_accuracy(rows: list[dict]) -> float:
    borderline = [row for row in rows if row.get("borderline")]
    return accuracy(
        [row.get("predicted_route") for row in borderline],
        [row.get("route") for row in borderline],
    )


def confusion_counts(rows: list[dict]) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {}
    for row in rows:
        expected = row.get("route")
        predicted = row.get("predicted_route")
        if expected is None or predicted is None:
            continue
        counts.setdefault(expected, {}).setdefault(predicted, 0)
        counts[expected][predicted] += 1
    return counts


def hit_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    if not relevant:
        return 0.0
    return float(bool(set(retrieved[:k]) & set(relevant)))


def recall_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(retrieved[:k]) & set(relevant)) / len(set(relevant))


def mrr(retrieved: list[str], relevant: list[str]) -> float:
    relevant_set = set(relevant)
    for rank, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in relevant_set:
            return 1 / rank
    return 0.0


def context_precision(retrieved: list[dict], relevant: list[str]) -> float:
    if not retrieved:
        return 0.0
    relevant_set = set(relevant)
    hits = sum(
        item.get("chunk_id") in relevant_set or item.get("doc_id") in relevant_set
        for item in retrieved
    )
    return hits / len(retrieved)


def solution_leak_in_retrieval(records: list[dict], hint_rows: set[str]) -> float:
    applicable = [record for record in records if record.get("row_id") in hint_rows]
    if not applicable:
        return 0.0
    leaks = sum(
        any(item.get("section") == "solution" for item in record.get("retrieved", []))
        for record in applicable
    )
    return leaks / len(applicable)


def retry_distribution(records: list[dict]) -> dict[int, int]:
    from collections import Counter

    counts = Counter(record.get("retry_count", 0) for record in records)
    return {key: counts[key] for key in sorted(counts)}


def grader_fixed_share(records: list[dict]) -> float:
    retried = [record for record in records if record.get("retry_count", 0) > 0]
    if not retried:
        return 0.0
    fixed = sum(bool(record.get("answer_grade", {}).get("passed")) for record in retried)
    return fixed / len(retried)


def percentile(values: list[float], quantile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def latency_summary(records: list[dict]) -> dict[str, float]:
    values = [float(record.get("latency_ms", 0.0)) for record in records]
    return {"p50": percentile(values, 0.50), "p95": percentile(values, 0.95)}


def path_latency(records: list[dict]) -> dict[str, dict[str, float]]:
    grouped: dict[str, list[dict]] = {}
    for record in records:
        route = record.get("route") or "unknown"
        path = record.get("help_mode") if route == "retrieve" else route
        grouped.setdefault(str(path), []).append(record)
    return {path: latency_summary(path_records) for path, path_records in grouped.items()}


def node_latency(records: list[dict]) -> dict[str, float]:
    import statistics

    totals: dict[str, list[float]] = {}
    for record in records:
        for node, duration in record.get("node_latency_ms", {}).items():
            totals.setdefault(node, []).append(float(duration))
    return {node: statistics.mean(values) for node, values in totals.items()}


def token_summary(records: list[dict]) -> dict[str, dict[str, int]]:
    grouped: dict[str, list[dict]] = {}
    for record in records:
        path = str(record.get("help_mode") or record.get("route") or "unknown")
        grouped.setdefault(path, []).append(record)
    return {
        path: {
            "prompt": sum(record.get("tokens", {}).get("prompt", 0) for record in path_records),
            "completion": sum(
                record.get("tokens", {}).get("completion", 0) for record in path_records
            ),
            "cost": 0,
        }
        for path, path_records in grouped.items()
    }


def load_jsonl(path: str) -> list[dict]:
    import json
    from pathlib import Path

    rows = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def group_by_split(records: list[dict]) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {"all": records}
    for split in ("in_corpus", "held_out"):
        result[split] = [record for record in records if record.get("split") == split]
    return result


def routing_metrics(records: list[dict], expected_rows: list[dict]) -> dict:
    expected_by_question = {row["question"]: row for row in expected_rows}
    classified = []
    for record in records:
        expected = expected_by_question.get(record.get("question"), {})
        if expected:
            classified.append(
                {
                    "question": record.get("question"),
                    "route": expected.get("route"),
                    "predicted_route": record.get("route"),
                    "borderline": expected.get("borderline", False),
                }
            )
    return {
        "route_accuracy": accuracy(
            [row["predicted_route"] for row in classified],
            [row["route"] for row in classified],
        ),
        "route_macro_f1": macro_f1(
            [row["predicted_route"] for row in classified],
            [row["route"] for row in classified],
        ),
        "borderline_accuracy": borderline_accuracy(classified),
        "confusion": confusion_counts(classified),
    }


def retrieval_metrics(records: list[dict], qa_rows: list[dict]) -> dict:
    qa_by_id = {row.get("row_id"): row for row in qa_rows}
    hit = []
    recall = []
    reciprocal_ranks = []
    precisions = []
    for record in records:
        row = qa_by_id.get(record.get("row_id"), {})
        relevant = row.get("source_ids", [])
        retrieved = [
            item.get("chunk_id") or item.get("doc_id") or ""
            for item in record.get("retrieved", [])
        ]
        hit.append(hit_at_k(retrieved, relevant, 5))
        recall.append(recall_at_k(retrieved, relevant, 5))
        reciprocal_ranks.append(mrr(retrieved, relevant))
        precisions.append(context_precision(record.get("retrieved", []), relevant))

    def mean(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    hint_rows = {row["row_id"] for row in qa_rows if row.get("help_mode") == "hint"}
    return {
        "hit_at_5": mean(hit),
        "recall_at_5": mean(recall),
        "mrr": mean(reciprocal_ranks),
        "context_precision": mean(precisions),
        "solution_leak_in_retrieval": solution_leak_in_retrieval(records, hint_rows),
    }


def compute_metrics(run_records: list[dict], qa_rows: list[dict], router_rows: list[dict]) -> dict:
    return {
        "splits": {
            split: {
                "routing": routing_metrics(records, router_rows),
                "retrieval": retrieval_metrics(records, qa_rows),
                "loops": {
                    "retry_distribution": retry_distribution(records),
                    "grader_fixed_share": grader_fixed_share(records),
                },
                "latency": {
                    "paths": path_latency(records),
                    "nodes": node_latency(records),
                    "tokens": token_summary(records),
                },
            }
            for split, records in group_by_split(run_records).items()
        }
    }


def run_metrics(run_id: str) -> dict:
    import json
    from pathlib import Path

    runs_dir = Path("docs/results/runs")
    records = load_jsonl(runs_dir / f"{run_id}.jsonl")
    qa_rows = load_jsonl("data/eval/qa.jsonl")
    router_rows = load_jsonl("data/eval/router.jsonl")
    metrics = compute_metrics(records, qa_rows, router_rows)
    output_dir = Path("docs/results")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    figures_dir = output_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    try:
        import matplotlib.pyplot as plt

        confusion = metrics["splits"]["all"]["routing"]["confusion"]
        labels = sorted(set(confusion) | {label for row in confusion.values() for label in row})
        matrix = [
            [confusion.get(expected, {}).get(predicted, 0) for predicted in labels]
            for expected in labels
        ]
        fig, axis = plt.subplots(figsize=(6, 5))
        axis.imshow(matrix)
        axis.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
        axis.set_yticks(range(len(labels)), labels)
        fig.tight_layout()
        fig.savefig(figures_dir / "confusion_matrix.png")
        plt.close(fig)
    except ImportError:
        pass
    return metrics