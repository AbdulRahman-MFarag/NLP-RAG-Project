"""Compare similarity and MMR search on the real index (stage 2.3, plan step 6).

Questions: the 20 hand-labelled queries in notebooks/omar/chunking/real_queries.json (each lists
the documents that answer it). For each search type, retrieve top_k chunks through
store.get_retriever and score at the document level:
  hit@k     - share of questions with a relevant document among the k chunks
  MRR       - mean of 1 / rank of the first chunk from a relevant document
  distinct  - mean number of different documents among the k chunks (MMR's selling point)

Run from the repository root (needs the index and LLM_API_KEY):
    python scripts/compare_search_types.py
Writes docs/results/search_type.md.
"""

import json
from pathlib import Path

from agentic_rag.config import settings
from agentic_rag.ingestion.clean import normalize_text
from agentic_rag.retrieval.store import get_retriever

REPO_ROOT = Path(__file__).resolve().parents[1]
QUERIES_PATH = REPO_ROOT / "notebooks" / "omar" / "chunking" / "real_queries.json"
REPORT_PATH = REPO_ROOT / "docs" / "results" / "search_type.md"
SEARCH_TYPES = ["similarity", "mmr"]


def first_relevant_rank(doc_ids: list[str], relevant: set[str]) -> int | None:
    """1-based rank of the first chunk that comes from a relevant document."""
    for rank, doc_id in enumerate(doc_ids, start=1):
        if doc_id in relevant:
            return rank
    return None


def evaluate(search_type: str, queries: list[dict]) -> tuple[dict, list[int | None]]:
    """Score one search type; return the summary row and the rank for every query."""
    retriever = get_retriever(k=settings.top_k, search_type=search_type)
    ranks = []
    distinct_counts = []
    for query in queries:
        documents = retriever.invoke(normalize_text(query["query"]))
        doc_ids = [document.metadata["doc_id"] for document in documents]
        ranks.append(first_relevant_rank(doc_ids, set(query["relevant_doc_ids"])))
        distinct_counts.append(len(set(doc_ids)))
    hits = [rank is not None for rank in ranks]
    reciprocal_ranks = [1 / rank if rank else 0.0 for rank in ranks]
    row = {
        "search_type": search_type,
        f"hit@{settings.top_k}": sum(hits) / len(hits),
        "mrr": sum(reciprocal_ranks) / len(reciprocal_ranks),
        "distinct_docs": sum(distinct_counts) / len(distinct_counts),
    }
    return row, ranks


def main() -> None:
    queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))
    rows = []
    ranks_by_type = {}
    for search_type in SEARCH_TYPES:
        row, ranks = evaluate(search_type, queries)
        rows.append(row)
        ranks_by_type[search_type] = ranks
        print(row)

    hit_key = f"hit@{settings.top_k}"
    lines = [
        "# Similarity vs MMR search (stage 2.3)",
        "",
        f"Index: `{settings.index_dir}` ({settings.embed_model}), k = {settings.top_k}, "
        f"fetch_k = {settings.fetch_k}, MMR lambda_mult = 0.5. Questions: the {len(queries)} "
        "hand-labelled queries in `notebooks/omar/chunking/real_queries.json`. "
        "Script: `scripts/compare_search_types.py`.",
        "",
        f"| search type | {hit_key} | MRR | distinct documents in top {settings.top_k} |",
        "|---|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['search_type']} | {row[hit_key]:.2f} | {row['mrr']:.3f} | {row['distinct_docs']:.2f} |"
        )
    winner = max(rows, key=lambda row: (row["mrr"], row[hit_key]))
    lines += [
        "",
        f"**Winner: {winner['search_type']}** (highest MRR, then {hit_key}). MMR trades relevance "
        "for variety: it returns more distinct documents, which helps only if the top chunks "
        "repeat one document. `SEARCH_TYPE` in `.env` switches it without code changes.",
        "",
        "Rank of the first relevant document per query (- = not in the top k):",
        "",
    ]
    lines.append("| query | " + " | ".join(SEARCH_TYPES) + " |")
    lines.append("|---|" + "---:|" * len(SEARCH_TYPES))
    for index, query in enumerate(queries):
        cells = [str(ranks_by_type[t][index] or "-") for t in SEARCH_TYPES]
        lines.append(f"| {query['query_id']}: {query['query']} | " + " | ".join(cells) + " |")
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
