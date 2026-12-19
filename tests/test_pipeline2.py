"""Pipeline 2 end to end: tests/data -> load_all -> clean -> chunk -> FAISS index -> filtered retriever.

Uses fake embeddings, so it runs offline. DeterministicFakeEmbedding gives identical text an
identical vector, so searching with a chunk's own text ranks that chunk first unless a filter
removes it.
"""

import json
import shutil
from pathlib import Path

import pytest

from agentic_rag.ingestion import build_index
from agentic_rag.ingestion.loaders import load_all
from agentic_rag.retrieval import store

TEST_DATA = Path(__file__).resolve().parent / "data"


@pytest.fixture
def knowledge_base(tmp_path, fake_embeddings):
    """Build an index from the test articles and the test problem; point the store at it."""
    raw_dir = tmp_path / "raw"
    shutil.copytree(TEST_DATA / "markdown", raw_dir / "cpalgo")
    sources_path = tmp_path / "sources.json"
    sources_path.write_text(
        json.dumps(
            [
                {
                    "id": "cpalgo",
                    "title": "Algorithms for Competitive Programming",
                    "url": "https://cp-algorithms.com",
                    "licence": "CC BY-SA 4.0",
                    "type": "git-md",
                    "doc_type": "explanation",
                },
                {
                    "id": "problems",
                    "title": "Project problem set",
                    "url": str(TEST_DATA / "problems"),
                    "licence": "Ours",
                    "type": "local-md",
                    "doc_type": "problem",
                },
            ]
        ),
        encoding="utf-8",
    )
    documents = load_all(sources_path=sources_path, raw_dir=raw_dir)
    metadata = build_index.build_index(
        documents=documents,
        embeddings=fake_embeddings,
        index_dir=tmp_path / "index",
        cache_dir=tmp_path / "cache",
    )

    original_index_dir = store.settings.index_dir
    object.__setattr__(store.settings, "index_dir", str(tmp_path / "index"))
    store.get_vectorstore.cache_clear()
    yield metadata
    object.__setattr__(store.settings, "index_dir", original_index_dir)
    store.get_vectorstore.cache_clear()


def solution_text() -> str:
    """The embedded text of the test problem's solution chunk, read back from the index."""
    for document in store.get_vectorstore().docstore._dict.values():
        if document.metadata["section"] == "solution":
            return document.page_content
    raise AssertionError("the index has no solution chunk")


def test_index_holds_articles_and_all_six_problem_sections(knowledge_base):
    assert knowledge_base["chunks_by_doc_type"]["problem"] == 6
    assert knowledge_base["chunks_by_doc_type"]["explanation"] == 3


def test_without_a_filter_the_solution_ranks_first_for_its_own_text(knowledge_base):
    results = store.get_retriever(k=4).invoke(solution_text())

    assert results[0].metadata["section"] == "solution"


def test_hint_retrieval_returns_k_chunks_and_never_a_solution(knowledge_base):
    results = store.get_retriever(k=4, exclude_sections=["solution"]).invoke(solution_text())

    assert len(results) == 4
    assert all(document.metadata["section"] != "solution" for document in results)


def test_doc_type_filter_keeps_only_problem_chunks(knowledge_base):
    results = store.get_retriever(k=4, doc_types=["problem"]).invoke("binary search")

    assert len(results) == 4
    assert {document.metadata["doc_type"] for document in results} == {"problem"}
