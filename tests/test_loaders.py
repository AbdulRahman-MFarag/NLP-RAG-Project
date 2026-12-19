import json
import shutil
from pathlib import Path

import pytest

from agentic_rag.ingestion.loaders import load_all


def test_load_all_dispatches_pdf_and_problem_sources(tmp_path):
    raw_dir = tmp_path / "raw"
    pdf_dir = raw_dir / "ods"
    pdf_dir.mkdir(parents=True)
    shutil.copy(Path(__file__).parent / "data" / "sample.pdf", pdf_dir / "ods.pdf")
    sources_path = tmp_path / "sources.json"
    sources_path.write_text(
        json.dumps(
            [
                {
                    "id": "ods",
                    "title": "Open Data Structures (C++ edition)",
                    "url": "https://opendatastructures.org/ods-cpp.pdf",
                    "licence": "CC BY 2.5",
                    "type": "pdf",
                    "doc_type": "book",
                    "skip_pages": [],
                },
                {
                    "id": "problems",
                    "title": "Project problems",
                    "url": str(Path(__file__).parent / "data" / "problems"),
                    "licence": "Ours",
                    "type": "local-md",
                    "doc_type": "problem",
                },
            ]
        ),
        encoding="utf-8",
    )

    documents = load_all(sources_path=sources_path, raw_dir=raw_dir)

    assert documents
    assert {document.metadata["source_id"] for document in documents} == {"ods", "problems"}


def test_load_all_creates_one_markdown_document_per_article(tmp_path):
    raw_dir = tmp_path / "raw"
    article_dir = raw_dir / "cpalgo" / "src" / "algebra"
    article_dir.mkdir(parents=True)
    fixtures_dir = Path(__file__).parent / "data" / "markdown"
    for fixture in fixtures_dir.glob("*.md"):
        shutil.copy(fixture, article_dir / fixture.name)
    sources_path = tmp_path / "sources.json"
    sources_path.write_text(
        json.dumps(
            [
                {
                    "id": "cpalgo",
                    "title": "cp-algorithms",
                    "url": "https://github.com/cp-algorithms/cp-algorithms.git",
                    "licence": "CC BY-SA 4.0",
                    "type": "git-md",
                    "doc_type": "explanation",
                }
            ]
        ),
        encoding="utf-8",
    )

    documents = load_all(sources_path=sources_path, raw_dir=raw_dir)

    assert len(documents) == 3
    assert {document.metadata["title"] for document in documents} == {
        "Binary Exponentiation",
        "Euclidean Algorithm",
        "Sieve of Eratosthenes",
    }
    assert all(document.metadata["doc_type"] == "explanation" for document in documents)


def test_load_all_splits_core_guidelines_into_individual_rules(tmp_path):
    raw_dir = tmp_path / "raw"
    guidelines_dir = raw_dir / "guidelines"
    guidelines_dir.mkdir(parents=True)
    (guidelines_dir / "CppCoreGuidelines.md").write_text(
        """# C++ Core Guidelines

### <a name="Rr-raii"></a>R.1: Manage resources automatically using RAII

Rule body for resource management.

### <a name="S-intro"></a>S: The shorthand notation

Section introduction, not a rule.

### <a name="F.2"></a>F.2: A function should perform a single logical operation

Rule body for functions.
""",
        encoding="utf-8",
    )
    sources_path = tmp_path / "sources.json"
    sources_path.write_text(
        json.dumps(
            [
                {
                    "id": "guidelines",
                    "title": "C++ Core Guidelines",
                    "url": "https://github.com/isocpp/CppCoreGuidelines.git",
                    "licence": "CC0 test fixture",
                    "type": "git-md",
                    "doc_type": "guideline",
                }
            ]
        ),
        encoding="utf-8",
    )

    documents = load_all(sources_path=sources_path, raw_dir=raw_dir)

    assert len(documents) == 2
    assert [document.metadata["title"] for document in documents] == [
        "R.1: Manage resources automatically using RAII",
        "F.2: A function should perform a single logical operation",
    ]
    assert all("Rule body" in document.page_content for document in documents)


PROBLEMS_FIXTURE = Path(__file__).resolve().parent / "data" / "problems"


def write_problem_source(tmp_path, problems_dir) -> Path:
    sources_path = tmp_path / "sources.json"
    sources_path.write_text(
        json.dumps(
            [
                {
                    "id": "problems",
                    "title": "Project problems",
                    "url": str(problems_dir),
                    "licence": "Ours",
                    "type": "local-md",
                    "doc_type": "problem",
                }
            ]
        ),
        encoding="utf-8",
    )
    return sources_path


def test_problem_files_load_with_front_matter_metadata(tmp_path):
    sources_path = write_problem_source(tmp_path, PROBLEMS_FIXTURE)

    documents = load_all(sources_path=sources_path, raw_dir=tmp_path / "raw")

    assert len(documents) == 1
    metadata = documents[0].metadata
    assert metadata["doc_type"] == "problem"
    assert metadata["problem_id"] == "arrays-900"
    assert metadata["title"] == "Running Maximum"
    assert metadata["topic"] == "arrays"
    assert metadata["difficulty"] == "easy"
    assert len(metadata["doc_id"]) == 16
    assert "## Solution" in documents[0].page_content


def test_problem_file_with_bad_difficulty_is_rejected(tmp_path):
    problems_dir = tmp_path / "problems"
    problems_dir.mkdir()
    (problems_dir / "bad.md").write_text(
        "---\nid: bad-001\ntitle: Bad\ntopic: arrays\ndifficulty: impossible\n---\n## Statement\nx\n",
        encoding="utf-8",
    )
    sources_path = write_problem_source(tmp_path, problems_dir)

    with pytest.raises(ValueError, match="difficulty"):
        load_all(sources_path=sources_path, raw_dir=tmp_path / "raw")
