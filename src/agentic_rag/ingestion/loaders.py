"""Load Markdown sources and dispatch book PDFs to the PDF parser."""

import html
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from langchain_community.document_loaders import TextLoader
from langchain_core.documents import Document

from agentic_rag.ingestion.pdf import load_pdf_documents


REPO_ROOT = Path(__file__).resolve().parents[3]
SOURCES_PATH = REPO_ROOT / "data" / "sources.json"
RAW_DIR = REPO_ROOT / "data" / "raw"
SUPPORTED = {".txt", ".md"}
_H1 = re.compile(r"^#\s+(?!#)(.+?)\s*#*\s*$", re.MULTILINE)
_GUIDELINE_HEADING = re.compile(
    r'^###\s*<a\b[^>]*\bname=["\'](?P<anchor>[^"\']+)["\'][^>]*>'
    r"(?P<inside>.*?)</a>\s*(?P<after>.*)$",
    re.IGNORECASE,
)
_GUIDELINE_RULE_TITLE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:\.\d+)+\s*:")


def _guideline_documents(source: dict[str, Any], path: Path, text: str) -> list[Document]:
    documents = []
    current_anchor: str | None = None
    current_title: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        if current_anchor is None or current_title is None:
            return
        digest = hashlib.sha1(f"{source['id']}{current_anchor}".encode("utf-8")).hexdigest()[:16]
        documents.append(
            Document(
                page_content="\n".join(current_lines).strip(),
                metadata={
                    "doc_id": digest,
                    "source_id": source["id"],
                    "title": current_title,
                    "doc_type": source["doc_type"],
                    "url": source["url"],
                    "licence": source["licence"],
                },
            )
        )

    for line in text.splitlines():
        match = _GUIDELINE_HEADING.match(line)
        if match is None:
            if current_title is not None:
                current_lines.append(line)
            continue

        flush()
        heading = " ".join((match.group("inside") + " " + match.group("after")).split())
        heading = html.unescape(re.sub(r"<[^>]+>", "", heading)).strip()
        current_anchor = match.group("anchor")
        current_title = heading if _GUIDELINE_RULE_TITLE.match(heading) else None
        current_lines = [line] if current_title is not None else []

    flush()
    if not documents:
        raise ValueError(f"No anchored guideline rules found in {path}")
    return documents


def load_documents(source: str | Path) -> list[Document]:
    path = Path(source)
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.suffix.lower() in SUPPORTED)
    docs = []
    for file in files:
        if file.suffix.lower() not in SUPPORTED:
            continue
        doc = TextLoader(str(file), encoding="utf-8").load()[0]
        text = "\n".join(line.rstrip() for line in doc.page_content.splitlines()).strip()
        if text:
            doc.page_content = text
            doc.metadata["source"] = str(file)
            docs.append(doc)
    return docs


def _load_markdown_source(source: dict[str, Any], source_dir: Path) -> list[Document]:
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Downloaded source directory does not exist: {source_dir}")

    documents = []
    for path in sorted(source_dir.rglob("*.md")):
        relative_path = path.relative_to(source_dir).as_posix()
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        if source["doc_type"] == "guideline":
            documents.extend(_guideline_documents(source, path, text))
            continue
        title_match = _H1.search(text)
        if title_match is None:
            raise ValueError(f"Markdown article has no top-level heading: {path}")
        title = title_match.group(1).strip()
        digest = hashlib.sha1(f"{source['id']}{relative_path}".encode("utf-8")).hexdigest()[:16]
        documents.append(
            Document(
                page_content=text,
                metadata={
                    "doc_id": digest,
                    "source_id": source["id"],
                    "title": title,
                    "doc_type": source["doc_type"],
                    "url": source["url"],
                    "licence": source["licence"],
                },
            )
        )
    return documents


_FRONT_MATTER = re.compile(r"\A---\s*\n(?P<fields>.*?)\n---\s*\n", re.DOTALL)
_PROBLEM_FIELDS = ("id", "title", "topic", "difficulty")
_DIFFICULTIES = {"easy", "medium", "hard"}


def _parse_front_matter(path: Path, text: str) -> dict[str, str]:
    """Read the simple `key: value` lines between the leading --- markers (no YAML dependency)."""
    match = _FRONT_MATTER.match(text)
    if match is None:
        raise ValueError(f"Problem file has no --- front matter: {path}")
    fields = {}
    for line in match.group("fields").splitlines():
        key, separator, value = line.partition(":")
        if separator:
            fields[key.strip()] = value.strip()
    missing = [name for name in _PROBLEM_FIELDS if not fields.get(name)]
    if missing:
        raise ValueError(f"Problem file {path} is missing front matter fields: {', '.join(missing)}")
    if fields["difficulty"] not in _DIFFICULTIES:
        raise ValueError(f"Problem file {path}: difficulty must be easy, medium or hard")
    return fields


def _load_problem_source(source: dict[str, Any], repo_root: Path) -> list[Document]:
    """One Document per problem file; the files are committed, so `url` is a repository path."""
    problems_dir = repo_root / source["url"]  # an absolute url (used by tests) replaces repo_root
    if not problems_dir.is_dir():
        raise FileNotFoundError(f"Problem directory does not exist: {problems_dir}")

    documents = []
    for path in sorted(problems_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        fields = _parse_front_matter(path, text)
        relative_path = path.relative_to(problems_dir).as_posix()
        digest = hashlib.sha1(f"{source['id']}{relative_path}".encode("utf-8")).hexdigest()[:16]
        documents.append(
            Document(
                page_content=text,  # the chunker strips the front matter
                metadata={
                    "doc_id": digest,
                    "source_id": source["id"],
                    "title": fields["title"],
                    "doc_type": "problem",
                    "url": f"{source['url']}/{relative_path}",
                    "licence": source["licence"],
                    "problem_id": fields["id"],
                    "topic": fields["topic"],
                    "difficulty": fields["difficulty"],
                },
            )
        )
    return documents


def load_all(
    source_ids: list[str] | None = None,
    sources_path: str | Path = SOURCES_PATH,
    raw_dir: str | Path = RAW_DIR,
) -> list[Document]:
    """Load every enabled book and Markdown source listed in the source manifest."""
    manifest_path = Path(sources_path)
    sources = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(sources, list):
        raise ValueError(f"{manifest_path} must contain a JSON list of sources")

    if source_ids is not None:
        requested = set(source_ids)
        available = {source["id"] for source in sources}
        unknown = requested - available
        if unknown:
            raise ValueError(f"Unknown source ids: {', '.join(sorted(unknown))}")
        sources = [source for source in sources if source["id"] in requested]

    root = Path(raw_dir)
    documents = []
    for source in sources:
        if source["doc_type"] == "problem":
            documents.extend(_load_problem_source(source, REPO_ROOT))
            continue
        source_dir = root / source["id"]
        if source["type"] == "pdf":
            pdf_path = source_dir / f"{source['id']}.pdf"
            if not pdf_path.is_file():
                raise FileNotFoundError(f"Downloaded PDF does not exist: {pdf_path}")
            documents.extend(load_pdf_documents(pdf_path, source))
        else:
            documents.extend(_load_markdown_source(source, source_dir))
    return documents
