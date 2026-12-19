import pytest
from fakes import rewrite_replies
from langgraph.types import Command
from pydantic import ValidationError

from langgraph.checkpoint.memory import MemorySaver

from agentic_rag.graph.builder import build_graph
from agentic_rag.graph.checkpoint import get_pending, graph_config
from agentic_rag.graph.names import DELIVER, REVIEW
from agentic_rag.graph.schemas import DocGrade, RouterResult
from agentic_rag.graph.state import (
    PER_TURN_DEFAULTS,
    PERSISTENT_FIELDS,
    TRACE_RESET,
    new_turn_input,
    trace_reducer,
)


def test_new_turn_input_resets_per_turn_fields_without_touching_memory():
    first = new_turn_input("first question")
    second = new_turn_input("second question")

    assert first["question"] == "first question"
    assert first["trace"] == [TRACE_RESET]
    assert not PERSISTENT_FIELDS.intersection(first)
    for field, default in PER_TURN_DEFAULTS.items():
        assert first[field] == default

    first["documents"].append("document")
    first["doc_grade"]["passed"] = True
    assert second["documents"] == []
    assert second["doc_grade"] == {}


def test_trace_reducer_can_start_a_fresh_trace():
    assert trace_reducer(["old trace"], [TRACE_RESET, "router: stub"]) == [
        "router: stub"
    ]


def test_contract_schemas_enforce_fixed_vocabularies_and_ranges():
    RouterResult(
        route="retrieve",
        help_mode="hint",
        complexity="simple",
        is_follow_up=False,
        confidence=0.8,
        reason="A DSA question.",
    )
    DocGrade(relevant=True, score=1.0, reason="Relevant.")

    with pytest.raises(ValidationError):
        RouterResult(
            route="unknown",
            help_mode="hint",
            complexity="simple",
            is_follow_up=False,
            confidence=0.8,
            reason="Invalid route.",
        )
    with pytest.raises(ValidationError):
        DocGrade(relevant=True, score=1.1, reason="Invalid score.")


def test_stub_graph_compiles_runs_and_exposes_mermaid(monkeypatch, fake_llm):
    from agentic_rag.retrieval import store

    class EmptyRetriever:
        def invoke(self, _query):
            return []

    monkeypatch.setattr(store, "get_retriever", lambda **_kwargs: EmptyRetriever())
    # Script the router's answer (3.1) and one reply per query rewrite (4.3).
    fake_llm.set([
        RouterResult(route="retrieve", help_mode="explain", complexity="simple",
                     is_follow_up=False, confidence=0.95, reason="test"),
        *rewrite_replies(),  # nothing is retrieved, so the query is rewritten until retries run out
    ])
    graph = build_graph(checkpointer=MemorySaver())
    assert graph.get_graph().draw_mermaid()

    result = graph.invoke(new_turn_input("Explain linked lists"), graph_config("contract"))
    assert get_pending(graph, "contract")["kind"] == "review"
    assert result["answer"] == "Answer generation is not connected yet."

    result = graph.invoke(Command(resume={"action": "approve"}), graph_config("contract"))
    trace_nodes = [
        line.split("#", maxsplit=1)[0].split(":", maxsplit=1)[0].strip()
        for line in result["trace"]
    ]

    assert trace_nodes[-2:] == [REVIEW, DELIVER]
    assert TRACE_RESET not in result["trace"]
