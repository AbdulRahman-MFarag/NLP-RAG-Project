"""Evaluation metrics (stage 8.2): pure functions over run records and dataset rows.

Every metric is reported per split (`in_corpus`, `held_out`) and for `all`, never mixed.
Inputs: run records (CONTRACT.md §12.4, `evaluation/records.py`) and the rows of
`data/eval/qa.jsonl` / `router.jsonl` (§12.3). Decision record: docs/decisions/8.2-metrics.md.
"""

import hashlib
import re
from collections import Counter, defaultdict
from collections.abc import Iterable

SPLITS = ("in_corpus", "held_out", "all")
PROBLEM_ID = re.compile(r"^[a-z]+-\d{3}$")  # e.g. arrays-001 (CONTRACT.md §12.1)
PROBLEM_SOURCE_ID = "problems"

# Price per million tokens, for cost per path. The NVIDIA API's free tier costs nothing, so the
# defaults are 0; pass real rates to latency_metrics() when the model or tier changes.
DEFAULT_PRICES = {"prompt": 0.0, "completion": 0.0}


def row_key(row: dict, index: int) -> str:
    """A dataset row's id, by the same rule as the 8.1 harness: row_id, then id, then its position."""
    return str(row.get("row_id", row.get("id", index)))


def exact_match(prediction: str, reference: str) -> float:
    """1.0 when the two texts are equal ignoring case and whitespace."""
    return float(" ".join(prediction.lower().split()) == " ".join(reference.lower().split()))


def by_split(records: list[dict]) -> dict[str, list[dict]]:
    """The records of each split, plus all of them."""
    groups = {split: [r for r in records if r.get("split") == split] for split in SPLITS[:2]}
    groups["all"] = list(records)
    return groups


def mean(values: Iterable[float]) -> float | None:
    values = list(values)
    return sum(values) / len(values) if values else None


def percentile(values: Iterable[float], q: float) -> float | None:
    """Linear-interpolated percentile (q in 0..100) of the values, or None if there are none."""
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * q / 100
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


# ---------------------------------------------------------------- routing (router.jsonl)

def macro_f1(gold: list[str], predicted: list[str]) -> float | None:
    """Mean F1 over the gold labels, so rare routes count as much as common ones."""
    labels = sorted(set(gold))
    if not labels:
        return None
    scores = []
    for label in labels:
        tp = sum(g == label and p == label for g, p in zip(gold, predicted))
        fp = sum(g != label and p == label for g, p in zip(gold, predicted))
        fn = sum(g == label and p != label for g, p in zip(gold, predicted))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return sum(scores) / len(scores)


def confusion_matrix(gold: list[str], predicted: list[str], labels: list[str]) -> list[list[int]]:
    """matrix[i][j] = how many rows with gold label i were predicted as label j."""
    index = {label: i for i, label in enumerate(labels)}
    matrix = [[0] * len(labels) for _ in labels]
    for g, p in zip(gold, predicted):
        if g in index and p in index:
            matrix[index[g]][index[p]] += 1
    return matrix


def routing_metrics(rows: list[dict], predictions: dict[str, dict]) -> dict:
    """Route and help-mode accuracy, macro-F1, borderline accuracy and the confusion matrix.

    `predictions` maps a router.jsonl row id (see row_key) to {"route", "help_mode"}.
    """
    keyed = [(row_key(row, index), row) for index, row in enumerate(rows)]
    scored = [(key, row) for key, row in keyed if key in predictions]
    gold = [row["route"] for _, row in scored]
    predicted = [predictions[key]["route"] for key, _ in scored]
    labels = ["chat", "out_of_scope", "clarify", "retrieve"]
    retrieve_rows = [(key, row) for key, row in scored if row["route"] == "retrieve" and row.get("help_mode")]
    borderline = [(key, row) for key, row in scored if row.get("borderline")]
    return {
        "n": len(scored),
        "route_accuracy": mean(float(g == p) for g, p in zip(gold, predicted)),
        "help_mode_accuracy": mean(
            float(predictions[key].get("help_mode") == row["help_mode"]) for key, row in retrieve_rows
        ),
        "macro_f1": macro_f1(gold, predicted),
        "borderline_accuracy": mean(float(predictions[key]["route"] == row["route"]) for key, row in borderline),
        "confusion": {"labels": labels, "matrix": confusion_matrix(gold, predicted, labels)},
    }


# ---------------------------------------------------------------- retrieval

def problem_doc_id(problem_id: str) -> str:
    """The doc_id the loader gives a problem file (sha1 of source id + file name, CONTRACT.md §6)."""
    return hashlib.sha1(f"{PROBLEM_SOURCE_ID}{problem_id}.md".encode("utf-8")).hexdigest()[:16]


def relevant_doc_ids(row: dict) -> set[str]:
    """The doc_ids that answer a qa.jsonl row: source_ids, with problem ids turned into doc_ids."""
    return {problem_doc_id(s) if PROBLEM_ID.match(s) else s for s in row.get("source_ids") or []}


def ranked_doc_ids(record: dict) -> list[str]:
    """The record's retrieved documents in rank order, each doc_id once."""
    ranked = []
    for item in sorted(record.get("retrieved") or [], key=lambda item: item.get("rank", 0)):
        if item.get("doc_id") and item["doc_id"] not in ranked:
            ranked.append(item["doc_id"])
    return ranked


def hit_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return float(any(doc_id in relevant for doc_id in ranked[:k]))


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return len(relevant & set(ranked[:k])) / len(relevant) if relevant else 0.0


def reciprocal_rank(ranked: list[str], relevant: set[str]) -> float:
    for rank, doc_id in enumerate(ranked, start=1):
        if doc_id in relevant:
            return 1 / rank
    return 0.0


def context_precision(record: dict) -> float | None:
    """Share of retrieved chunks that survived document grading (the ones the answer could cite)."""
    retrieved = {item["chunk_id"] for item in record.get("retrieved") or [] if item.get("chunk_id")}
    if not retrieved:
        return None
    kept = {source["chunk_id"] for source in record.get("sources") or []}
    return len(retrieved & kept) / len(retrieved)


def retrieved_a_solution(record: dict) -> bool:
    return any(item.get("section") == "solution" for item in record.get("retrieved") or [])


def retrieval_metrics(records: list[dict], rows_by_id: dict[str, dict], k: int = 4) -> dict:
    """hit@k, recall@k, MRR, context precision and the hint-mode solution-leak rate, per split.

    Ranking metrics use first turns of rows that list source_ids; the leak rate uses every hint
    turn (each turn retrieves again) and should be 0.
    """
    result = {}
    for split, group in by_split(records).items():
        labelled = [
            (ranked_doc_ids(r), relevant_doc_ids(rows_by_id[r["row_id"]]))
            for r in group
            if r.get("turn", 1) == 1 and relevant_doc_ids(rows_by_id.get(r["row_id"], {}))
        ]
        hints = [r for r in group if r.get("help_mode") == "hint"]
        result[split] = {
            "n": len(labelled),
            f"hit@{k}": mean(hit_at_k(ranked, relevant, k) for ranked, relevant in labelled),
            f"recall@{k}": mean(recall_at_k(ranked, relevant, k) for ranked, relevant in labelled),
            "mrr": mean(reciprocal_rank(ranked, relevant) for ranked, relevant in labelled),
            "context_precision": mean(
                p for p in (context_precision(r) for r in group) if p is not None
            ),
            "hint_turns": len(hints),
            "solution_leak_in_retrieval": mean(float(retrieved_a_solution(r)) for r in hints),
        }
    return result


# ---------------------------------------------------------------- loops

def loop_metrics(records: list[dict]) -> dict:
    """Retry distribution, and the share of retried answers that ended up passing the grader."""
    result = {}
    for split, group in by_split(records).items():
        retried = [r for r in group if r.get("retry_count", 0) > 0]
        counts = Counter(r.get("retry_count", 0) for r in group)
        result[split] = {
            "n": len(group),
            "retries": {str(n): counts.get(n, 0) for n in sorted(set(counts) | {0, 1, 2})},
            "fixed_on_retry": mean(float(bool((r.get("answer_grade") or {}).get("passed"))) for r in retried),
        }
    return result


# ---------------------------------------------------------------- latency and cost

def path_of(record: dict) -> str:
    """The path a turn took: the route for chat / out_of_scope / clarify, else the help mode."""
    route = record.get("route")
    if route == "retrieve":
        return record.get("help_mode") or "retrieve"
    return route or "unknown"


def latency_metrics(records: list[dict], prices: dict[str, float] | None = None) -> dict:
    """p50/p95 latency, mean per-node latency, tokens and cost per path, per split.

    latency_ms excludes human time: the harness auto-resumes pauses. Failed turns are skipped.
    """
    prices = prices or DEFAULT_PRICES
    result = {}
    for split, group in by_split(records).items():
        paths = defaultdict(list)
        for record in group:
            if not record.get("error"):
                paths[path_of(record)].append(record)
        per_path = {}
        for path, items in sorted(paths.items()):
            nodes = sorted({node for r in items for node in r.get("node_latency_ms") or {}})
            prompt = mean((r.get("tokens") or {}).get("prompt", 0) for r in items) or 0.0
            completion = mean((r.get("tokens") or {}).get("completion", 0) for r in items) or 0.0
            per_path[path] = {
                "n": len(items),
                "p50_ms": percentile((r["latency_ms"] for r in items), 50),
                "p95_ms": percentile((r["latency_ms"] for r in items), 95),
                "node_mean_ms": {
                    node: mean((r.get("node_latency_ms") or {}).get(node, 0.0) for r in items) for node in nodes
                },
                "tokens_mean": {"prompt": prompt, "completion": completion},
                "cost_mean_usd": (prompt * prices["prompt"] + completion * prices["completion"]) / 1_000_000,
            }
        result[split] = {"errors": sum(bool(r.get("error")) for r in group), "paths": per_path}
    return result


# ---------------------------------------------------------------- everything

def compute_metrics(
    records: list[dict],
    qa_rows: list[dict],
    router_rows: list[dict] | None = None,
    router_predictions: dict[str, dict] | None = None,
    k: int = 4,
) -> dict:
    """All 8.2 metrics for one run, ready to be written as docs/results/metrics.json."""
    metrics: dict = {"run_id": records[0]["run_id"] if records else None,
                     "graph": records[0].get("graph") if records else None}
    if records:  # retrieval, loops and latency need a harness run (8.1)
        rows_by_id = {row_key(row, index): row for index, row in enumerate(qa_rows)}
        metrics["retrieval"] = retrieval_metrics(records, rows_by_id, k)
        metrics["loops"] = loop_metrics(records)
        metrics["latency"] = latency_metrics(records)
    if router_rows is not None and router_predictions is not None:
        metrics["routing"] = routing_metrics(router_rows, router_predictions)
    return metrics
