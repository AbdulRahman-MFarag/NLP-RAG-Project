"""Chunking experiment for stage 2.2 (PROJECT_PLAN 2.2 step 6).

Question: which chunk_size, and should the embedded text carry the contextual header?

Grid: chunk_size in 500 / 1000 / 1500, chunk_overlap = 15% of chunk_size
(150 at 1000, the value in config.py), embedded text "with header" (chunk.page_content)
or "without header" (metadata["display_text"]). That is 3 x 2 = 6 configurations.

For each configuration:
  1. clean the documents (clean_documents), then chunk them (chunk_documents)
  2. embed every chunk (unit-length vectors, so cosine = dot product)
  3. clean each query with normalize_text (same cleaning as the documents) and embed it
  4. rank all chunks by cosine, then keep the first chunk of each doc_id: a DOCUMENT ranking
  5. score hit@1, hit@5 and MRR against the hand-labelled documents in real_queries.json

Two embedders (--embedder):
  nvidia   the production model (settings.embed_model, nemotron-3.5-embed-1b) through the same
           disk cache as agentic-rag-index, so a re-run costs nothing. Needs LLM_API_KEY.
           Results go to results/nvidia/.
  minilm   sentence-transformers/all-MiniLM-L6-v2, local and free, the stand-in used before we
           had an API key. It reads only the first 256 word pieces of each text. Results go to results/.

Run from the repository root:
    .venv/Scripts/python notebooks/omar/chunking/chunking_experiment.py --embedder nvidia
    .venv/Scripts/python notebooks/omar/chunking/chunking_experiment.py --embedder minilm
    add --documents-pickle docs.pkl to skip load_all()
"""

import argparse
import json
import os
import pickle
import statistics
import time
from pathlib import Path

# The MiniLM model is already in the local Hugging Face cache; don't ask the Hub for updates.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import matplotlib  # noqa: E402

matplotlib.use("Agg")  # write PNG files only, never open a window
import matplotlib.pyplot as plt  # noqa: E402
import numpy  # noqa: E402
import pandas  # noqa: E402
from langchain_core.documents import Document  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402

from agentic_rag import llm  # noqa: E402
from agentic_rag.config import settings  # noqa: E402
from agentic_rag.ingestion.build_index import (  # noqa: E402
    DEFAULT_CACHE_DIR,
    embed_in_batches,
    make_cached_embedder,
)
from agentic_rag.ingestion.chunking import chunk_documents  # noqa: E402
from agentic_rag.ingestion.clean import clean_documents, normalize_text  # noqa: E402
from agentic_rag.ingestion.loaders import load_all  # noqa: E402

EXPERIMENT_DIR = Path(__file__).resolve().parent
QUERIES_PATH = EXPERIMENT_DIR / "real_queries.json"
RESULTS_DIR = EXPERIMENT_DIR / "results"

CHUNK_SIZES = [500, 1000, 1500]
OVERLAP_SHARE = 0.15  # chunk_overlap = 15% of chunk_size; 150 at 1000 matches config.py
HEADER_MODES = ["with header", "without header"]
TOP_K_VALUES = [1, 5]

MINILM_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MINILM_BATCH_SIZE = 64


class MiniLMEmbedder:
    """Local, free stand-in model. It reads only the first max_seq_length word pieces of a text."""

    name = MINILM_MODEL_NAME
    results_dir = RESULTS_DIR

    def __init__(self) -> None:
        self.model = SentenceTransformer(MINILM_MODEL_NAME, device="cpu")

    def embed_documents(self, texts: list[str]) -> numpy.ndarray:
        return self._encode(texts)

    def embed_queries(self, texts: list[str]) -> numpy.ndarray:
        return self._encode(texts)

    def _encode(self, texts: list[str]) -> numpy.ndarray:
        return self.model.encode(
            texts,
            batch_size=MINILM_BATCH_SIZE,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )

    def share_over_limit(self, texts: list[str]) -> float:
        """Share of texts longer than the model's max_seq_length, i.e. cut off before embedding."""
        over_limit = 0
        for text in texts:
            word_piece_count = len(self.model.tokenizer.encode(text, add_special_tokens=True))
            if word_piece_count > self.model.max_seq_length:
                over_limit += 1
        return over_limit / len(texts)


class NvidiaEmbedder:
    """The production embedding model, cached on disk exactly like agentic-rag-index caches it."""

    name = settings.embed_model
    results_dir = RESULTS_DIR / "nvidia"

    def __init__(self) -> None:
        self.embeddings = llm.get_embeddings()
        self.cached = make_cached_embedder(self.embeddings, DEFAULT_CACHE_DIR)

    def embed_documents(self, texts: list[str]) -> numpy.ndarray:
        return unit_length(numpy.array(embed_in_batches(texts, self.cached)))

    def embed_queries(self, texts: list[str]) -> numpy.ndarray:
        # embed_query sends input_type="query"; NVIDIA's retrieval models embed questions differently.
        vectors = []
        for text in texts:
            vectors.append(self.embeddings.embed_query(text))
        return unit_length(numpy.array(vectors))

    def share_over_limit(self, texts: list[str]) -> float:
        """Our chunks are far below this model's input limit, so none is cut off."""
        return 0.0


def unit_length(vectors: numpy.ndarray) -> numpy.ndarray:
    """Scale every row to length 1, so a dot product is the cosine similarity."""
    return vectors / numpy.linalg.norm(vectors, axis=1, keepdims=True)


# ---------------------------------------------------------------- metrics (written by hand)


def compute_hit_at_k(ranked_doc_ids: list[str], relevant_doc_ids: list[str], k: int) -> float:
    """1.0 if at least one relevant document is in the top k, else 0.0."""
    for doc_id in ranked_doc_ids[:k]:
        if doc_id in relevant_doc_ids:
            return 1.0
    return 0.0


def find_first_relevant_rank(ranked_doc_ids: list[str], relevant_doc_ids: list[str]) -> int | None:
    """Position (1 = top) of the first relevant document, or None if none is ranked."""
    for position, doc_id in enumerate(ranked_doc_ids, start=1):
        if doc_id in relevant_doc_ids:
            return position
    return None


def compute_reciprocal_rank(ranked_doc_ids: list[str], relevant_doc_ids: list[str]) -> float:
    """1 / position of the first relevant document: 1.0 if first, 0.5 if second, 0 if absent."""
    position = find_first_relevant_rank(ranked_doc_ids, relevant_doc_ids)
    if position is None:
        return 0.0
    return 1.0 / position


def compute_mean(values: list[float]) -> float:
    """Plain average of a list of numbers."""
    return sum(values) / len(values)


def run_metric_sanity_checks() -> None:
    """Check the metric functions on tiny hand-made rankings before trusting them."""
    ranking = ["a", "b", "c", "d", "e", "f"]
    assert compute_hit_at_k(ranking, ["a"], 1) == 1.0
    assert compute_hit_at_k(ranking, ["b"], 1) == 0.0
    assert compute_hit_at_k(ranking, ["e"], 5) == 1.0
    assert compute_hit_at_k(ranking, ["f"], 5) == 0.0
    assert compute_hit_at_k(ranking, ["z", "c"], 5) == 1.0  # one of several labels is enough
    assert compute_reciprocal_rank(ranking, ["a"]) == 1.0
    assert compute_reciprocal_rank(ranking, ["c"]) == 1.0 / 3
    assert compute_reciprocal_rank(ranking, ["d", "b"]) == 0.5  # the FIRST relevant one counts
    assert compute_reciprocal_rank(ranking, ["z"]) == 0.0
    assert find_first_relevant_rank(ranking, ["f"]) == 6
    assert compute_mean([1.0, 0.0, 0.5]) == 0.5


# ---------------------------------------------------------------- data


def load_documents(documents_pickle: str | None) -> list[Document]:
    """Load the raw documents with load_all(), or from a pickle of them to save ~2 minutes."""
    if documents_pickle is None:
        return load_all()
    with open(documents_pickle, "rb") as pickle_file:
        return pickle.load(pickle_file)


def load_queries(queries_path: Path) -> list[dict]:
    """Read the hand-labelled queries (labelled before any retrieval was run)."""
    return json.loads(queries_path.read_text(encoding="utf-8"))


def check_labels_exist(queries: list[dict], cleaned_documents: list[Document]) -> None:
    """Fail loudly if a labelled doc_id was dropped by cleaning (too short or duplicate)."""
    known_doc_ids = set()
    for document in cleaned_documents:
        known_doc_ids.add(document.metadata["doc_id"])
    for query in queries:
        for doc_id in query["relevant_doc_ids"]:
            if doc_id not in known_doc_ids:
                raise ValueError(f"{query['query_id']}: labelled doc_id {doc_id} is not in the corpus")


# ---------------------------------------------------------------- one configuration


def overlap_for(chunk_size: int) -> int:
    """The overlap rule of this experiment: 15% of chunk_size, rounded to a whole character."""
    return round(chunk_size * OVERLAP_SHARE)


def texts_to_embed(chunks: list[Document], header_mode: str) -> list[str]:
    """page_content (header + text) or display_text (text only), depending on the mode."""
    texts = []
    for chunk in chunks:
        if header_mode == "with header":
            texts.append(chunk.page_content)
        else:
            texts.append(chunk.metadata["display_text"])
    return texts


def chunk_ranking_to_document_ranking(
    chunk_order: numpy.ndarray, chunk_doc_ids: list[str]
) -> list[str]:
    """Walk the chunks best-first and keep each doc_id the first time it appears."""
    ranked_doc_ids = []
    seen_doc_ids = set()
    for chunk_position in chunk_order:
        doc_id = chunk_doc_ids[chunk_position]
        if doc_id in seen_doc_ids:
            continue
        seen_doc_ids.add(doc_id)
        ranked_doc_ids.append(doc_id)
    return ranked_doc_ids


def rank_documents_for_query(
    query_vector: numpy.ndarray, chunk_vectors: numpy.ndarray, chunk_doc_ids: list[str]
) -> list[str]:
    """Rank every document for one query by its best chunk's cosine similarity."""
    similarities = chunk_vectors @ query_vector
    chunk_order = numpy.argsort(-similarities)  # highest similarity first
    return chunk_ranking_to_document_ranking(chunk_order, chunk_doc_ids)


def chunk_statistics(chunks: list[Document]) -> dict:
    """Chunk count, median and total n_tokens (cl100k tokens of display_text)."""
    token_counts = []
    for chunk in chunks:
        token_counts.append(chunk.metadata["n_tokens"])
    return {
        "chunk_count": len(chunks),
        "median_n_tokens": statistics.median(token_counts),
        "total_tokens": sum(token_counts),
    }


def evaluate_configuration(
    embedder: MiniLMEmbedder | NvidiaEmbedder,
    chunks: list[Document],
    header_mode: str,
    queries: list[dict],
    query_vectors: numpy.ndarray,
) -> tuple[dict, dict[str, int | None]]:
    """Embed the chunks for one header mode, rank, and return (scores row, rank per query)."""
    texts = texts_to_embed(chunks, header_mode)
    chunk_doc_ids = []
    for chunk in chunks:
        chunk_doc_ids.append(chunk.metadata["doc_id"])

    start_time = time.perf_counter()
    chunk_vectors = embedder.embed_documents(texts)
    embedding_seconds = time.perf_counter() - start_time

    hits_by_k: dict[int, list[float]] = {}
    for k in TOP_K_VALUES:
        hits_by_k[k] = []
    reciprocal_ranks = []
    rank_by_query: dict[str, int | None] = {}
    for query, query_vector in zip(queries, query_vectors, strict=True):
        ranked_doc_ids = rank_documents_for_query(query_vector, chunk_vectors, chunk_doc_ids)
        relevant_doc_ids = query["relevant_doc_ids"]
        for k in TOP_K_VALUES:
            hits_by_k[k].append(compute_hit_at_k(ranked_doc_ids, relevant_doc_ids, k))
        reciprocal_ranks.append(compute_reciprocal_rank(ranked_doc_ids, relevant_doc_ids))
        rank_by_query[query["query_id"]] = find_first_relevant_rank(ranked_doc_ids, relevant_doc_ids)

    row = {
        "embedding_seconds": round(embedding_seconds, 1),
        "share_over_model_limit": round(embedder.share_over_limit(texts), 3),
    }
    for k in TOP_K_VALUES:
        row[f"hit@{k}"] = compute_mean(hits_by_k[k])
    row["mrr"] = compute_mean(reciprocal_ranks)
    return row, rank_by_query


# ---------------------------------------------------------------- outputs


def config_label(chunk_size: int, header_mode: str) -> str:
    """Short column name for one configuration, e.g. '1000 with header'."""
    return f"{chunk_size} {header_mode}"


def save_mrr_chart(results: pandas.DataFrame, chart_path: Path, model_name: str) -> None:
    """Grouped bar chart: one group per chunk_size, one bar per header mode."""
    bar_width = 0.38
    bar_colors = {"with header": "#3b6ea8", "without header": "#c9a227"}
    figure, axes = plt.subplots(figsize=(7, 4.2))
    group_positions = numpy.arange(len(CHUNK_SIZES))
    for mode_index, header_mode in enumerate(HEADER_MODES):
        mrr_values = []
        for chunk_size in CHUNK_SIZES:
            is_row = (results["chunk_size"] == chunk_size) & (results["embedded_text"] == header_mode)
            mrr_values.append(float(results.loc[is_row, "mrr"].iloc[0]))
        offset = (mode_index - 0.5) * bar_width
        bars = axes.bar(
            group_positions + offset, mrr_values, bar_width,
            label=header_mode, color=bar_colors[header_mode],
        )
        axes.bar_label(bars, fmt="%.3f", padding=2, fontsize=9)
    axes.set_xticks(group_positions)
    axes.set_xticklabels([f"{size} chars" for size in CHUNK_SIZES])
    axes.set_xlabel("chunk_size (overlap = 15%)")
    axes.set_ylabel("document-level MRR")
    axes.set_ylim(0, 1.15)  # head room above the bars for the legend
    axes.set_title(f"Chunking experiment: MRR on 20 real queries ({model_name.split('/')[1]})")
    axes.legend(frameon=False, loc="upper center", ncol=2)
    axes.spines[["top", "right"]].set_visible(False)
    figure.tight_layout()
    figure.savefig(chart_path, dpi=150)
    plt.close(figure)


def count_wins_and_losses(
    rank_table: pandas.DataFrame, better_column: str, other_column: str
) -> tuple[int, int, int]:
    """Per query: how often better_column ranks the first relevant document higher, lower, equal."""
    wins = 0
    losses = 0
    ties = 0
    for _, row in rank_table.iterrows():
        better_rank = row[better_column]
        other_rank = row[other_column]
        if better_rank < other_rank:
            wins += 1
        elif better_rank > other_rank:
            losses += 1
        else:
            ties += 1
    return wins, losses, ties


def parse_arguments() -> argparse.Namespace:
    """Read the command-line flags."""
    parser = argparse.ArgumentParser(description="Chunk size x contextual header experiment.")
    parser.add_argument(
        "--documents-pickle",
        help="pickle of the load_all() documents; default: call load_all() (about 2 minutes)",
    )
    parser.add_argument(
        "--embedder",
        choices=["nvidia", "minilm"],
        default="nvidia",
        help="nvidia: the production model (needs LLM_API_KEY); minilm: local stand-in",
    )
    return parser.parse_args()


def main() -> None:
    """Run the 6 configurations and write the CSVs and the chart."""
    run_metric_sanity_checks()
    arguments = parse_arguments()
    total_start_time = time.perf_counter()

    documents = load_documents(arguments.documents_pickle)
    cleaned_documents, cleaning_report = clean_documents(documents)
    print(cleaning_report.summary(), flush=True)
    queries = load_queries(QUERIES_PATH)
    check_labels_exist(queries, cleaned_documents)

    if arguments.embedder == "nvidia":
        embedder = NvidiaEmbedder()
    else:
        embedder = MiniLMEmbedder()
    results_dir = embedder.results_dir
    results_dir.mkdir(parents=True, exist_ok=True)
    print(f"embedding model: {embedder.name}", flush=True)
    query_texts = []
    for query in queries:
        query_texts.append(normalize_text(query["query"]))  # the same cleaning as documents
    query_vectors = embedder.embed_queries(query_texts)

    result_rows = []
    query_ids = []
    for query in queries:
        query_ids.append(query["query_id"])
    rank_table = pandas.DataFrame({"query_id": query_ids, "query": query_texts})
    for chunk_size in CHUNK_SIZES:
        chunk_overlap = overlap_for(chunk_size)
        chunks = chunk_documents(cleaned_documents, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        stats = chunk_statistics(chunks)
        for header_mode in HEADER_MODES:
            row, rank_by_query = evaluate_configuration(
                embedder, chunks, header_mode, queries, query_vectors
            )
            full_row = {
                "chunk_size": chunk_size,
                "chunk_overlap": chunk_overlap,
                "embedded_text": header_mode,
                **stats,
                **row,
            }
            result_rows.append(full_row)
            ranks_in_query_order = []
            for query_id in query_ids:
                ranks_in_query_order.append(rank_by_query[query_id])
            rank_table[config_label(chunk_size, header_mode)] = ranks_in_query_order
            print(
                f"{chunk_size:>5} {header_mode:<15} chunks={stats['chunk_count']:>6} "
                f"hit@1={row['hit@1']:.2f} hit@5={row['hit@5']:.2f} mrr={row['mrr']:.3f} "
                f"({row['embedding_seconds']} s)",
                flush=True,  # show progress even when the output goes to a file
            )

    results = pandas.DataFrame(result_rows)
    results.to_csv(results_dir / "chunking_results.csv", index=False, float_format="%.3f")
    rank_table.to_csv(results_dir / "chunking_per_query_ranks.csv", index=False)
    save_mrr_chart(results, results_dir / "chunking_mrr.png", embedder.name)

    # Winner: highest MRR; ties broken by hit@5, then by fewer chunks (cheaper index).
    ordered = results.sort_values(["mrr", "hit@5", "chunk_count"], ascending=[False, False, True])
    winner = ordered.iloc[0]
    runner_up = ordered.iloc[1]
    winner_column = config_label(int(winner["chunk_size"]), winner["embedded_text"])
    print(f"\nResults (also in {results_dir.relative_to(EXPERIMENT_DIR)}/chunking_results.csv):")
    print(results.to_string(index=False))
    print(f"\nWinner: {winner_column} (MRR {winner['mrr']:.3f})")
    for row_index in range(1, len(ordered)):
        other = ordered.iloc[row_index]
        other_column = config_label(int(other["chunk_size"]), other["embedded_text"])
        wins, losses, ties = count_wins_and_losses(rank_table, winner_column, other_column)
        print(f"  vs {other_column:<22} better on {wins:>2}, worse on {losses:>2}, equal on {ties:>2}")
    print(f"Runner-up MRR gap: {winner['mrr'] - runner_up['mrr']:.3f}")
    print(f"Total runtime: {time.perf_counter() - total_start_time:.0f} s")


if __name__ == "__main__":
    main()
