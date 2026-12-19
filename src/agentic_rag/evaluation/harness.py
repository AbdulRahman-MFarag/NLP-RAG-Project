"""Deterministic evaluation harness."""

import json
import time
import uuid
from pathlib import Path
from typing import Literal

from langgraph.types import Command

from agentic_rag.api.fake import ScriptedFakeRuntime
from agentic_rag.graph.builder import build_baseline_graph, build_graph
from agentic_rag.graph.checkpoint import get_pending, graph_config
from agentic_rag.graph.state import new_turn_input
from agentic_rag import llm
from agentic_rag.retrieval import store


def _jsonl(path: str | Path) -> list[dict]:
    rows = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _auto_resume(row: dict, pending: dict) -> dict:
    kind = pending.get("kind")
    if kind == "solution_gate":
        return {"choice": "full" if row.get("help_mode") == "full_solution" else "hint"}
    if kind == "review":
        return {"action": "approve"}
    if kind == "clarification":
        return {"clarification": row.get("clarification") or "no further details"}
    return {}


def _documents(state: dict) -> list[dict]:
    output = []
    for rank, document in enumerate(state.get("documents", []), start=1):
        metadata = getattr(document, "metadata", {}) or {}
        output.append({
            "chunk_id": metadata.get("chunk_id", ""),
            "doc_id": metadata.get("doc_id", ""),
            "section": metadata.get("section", ""),
            "doc_type": metadata.get("doc_type", ""),
            "rank": rank,
            "text": metadata.get("display_text") or document.page_content,
        })
    return output


def run(
    graph: Literal["agentic", "baseline"] = "agentic",
    dataset: str = "data/eval/qa.jsonl",
    split: str | None = None,
    limit: int | None = None,
    fake_mode: bool = False,
) -> str:
    """Run rows with provider dependencies by default, or scripted fakes for CI."""
    if graph not in {"agentic", "baseline"}:
        raise ValueError("graph must be 'agentic' or 'baseline'")
    if split not in {None, "in_corpus", "held_out"}:
        raise ValueError("split must be 'in_corpus', 'held_out', or None")
    if limit is not None and limit < 0:
        raise ValueError("limit must be non-negative")
    if not Path(dataset).is_file():
        raise FileNotFoundError(dataset)
    if not isinstance(fake_mode, bool):
        raise ValueError("fake_mode must be a bool.")
    if fake_mode:
        runtime = ScriptedFakeRuntime()
        llm_get_llm = llm.get_llm
        store_get_retriever = store.get_retriever
        llm.get_llm = runtime.get_llm
        store.get_retriever = runtime.get_retriever

    run_id = uuid.uuid4().hex[:12]
    output_dir = Path("docs/results/runs")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{run_id}.jsonl"

    try:
        compiled = build_baseline_graph() if graph == "baseline" else build_graph()
        rows = _jsonl(dataset)
        if split:
            rows = [row for row in rows if row.get("split") == split]
        if limit is not None:
            rows = rows[:limit]

        with output_path.open("w", encoding="utf-8") as handle:
            for index, row in enumerate(rows):
                thread_id = f"{run_id}-{index}"
                config = graph_config(thread_id)
                is_hint_ladder = (
                    graph == "agentic"
                    and row.get("split") == "held_out"
                    and row.get("help_mode") == "hint"
                )
                questions = (
                    [row["question"], "another hint", "another hint"]
                    if is_hint_ladder
                    else [row["question"]]
                )

                for turn, question in enumerate(questions, start=1):
                    started = time.perf_counter()
                    node_latency: dict[str, float] = {}
                    pauses = []
                    error = ""
                    values = {}

                    try:
                        if graph == "baseline":
                            values = compiled.invoke({"question": question}, config)
                        else:
                            values = compiled.invoke(new_turn_input(question), config)

                            while pending := get_pending(compiled, thread_id):
                                pauses.append(pending["kind"])
                                resume_value = _auto_resume(row, pending)
                                values = compiled.invoke(
                                    Command(resume=resume_value),
                                    config,
                                )
                    except Exception as caught:
                        error = f"{type(caught).__name__}: {caught}"

                    latency = (time.perf_counter() - started) * 1000
                    record = {
                        "run_id": run_id,
                        "row_id": row.get("row_id", row.get("id", str(index))),
                        "graph": graph,
                        "split": row.get("split"),
                        "turn": turn,
                        "route": values.get("route"),
                        "help_mode": values.get("help_mode") or row.get("help_mode"),
                        "hint_level": values.get("hint_level", 0),
                        "retry_count": values.get("retry_count", 0),
                        "pauses_hit": pauses,
                        "trace": list(values.get("trace", [])),
                        "retrieved": _documents(values),
                        "answer": values.get("answer", ""),
                        "sources": values.get("sources", []),
                        "code_check": values.get("code_check", {}),
                        "answer_grade": values.get("answer_grade", {}),
                        "execution_mode": "scripted_fake" if fake_mode else "provider",
                        "low_confidence": values.get("low_confidence", False),
                        "latency_ms": latency,
                        "node_latency_ms": node_latency,
                        "tokens": {"prompt": 0, "completion": 0},
                        "error": error,
                    }
                    handle.write(json.dumps(record, default=str) + "\n")
                    if error:
                        break
    finally:
        if fake_mode:
            llm.get_llm = llm_get_llm
            store.get_retriever = store_get_retriever

    return run_id
