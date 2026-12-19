"""Integration tests for checkpointer-backed interrupt/resume behavior."""

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from agentic_rag.graph.nodes.clarify import ask_user_node, make_clarifying_question_node
from agentic_rag.graph.nodes.solution_gate import solution_gate_node
from agentic_rag.graph.state import GraphState


def _single_node_graph(name, node):
    builder = StateGraph(GraphState)
    builder.add_node(name, node)
    builder.add_edge(START, name)
    builder.add_edge(name, END)
    return builder.compile(checkpointer=MemorySaver())


def test_clarification_pause_resumes_without_recalling_question_llm(fake_llm):
    fake_llm.set([AIMessage(content="What error message does the compiler show?")])
    clarification = "It says: expected ';' before return."
    graph_builder = StateGraph(GraphState)
    graph_builder.add_node("make_clarifying_question", make_clarifying_question_node)
    graph_builder.add_node("ask_user", ask_user_node)
    graph_builder.add_edge(START, "make_clarifying_question")
    graph_builder.add_edge("make_clarifying_question", "ask_user")
    graph_builder.add_edge("ask_user", END)
    graph = graph_builder.compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "clarification-test"}}

    pending = graph.invoke({"question": "My C++ code does not work."}, config)

    assert len(fake_llm.calls) == 1
    assert "My C++ code does not work." in fake_llm.calls[0]
    assert "clarification" not in pending
    pause = graph.get_state(config).tasks[0].interrupts[0].value
    assert pause == {
        "kind": "clarification",
        "question": "My C++ code does not work.",
        "clarifying_question": "What error message does the compiler show?",
    }

    resumed = graph.invoke(
        Command(resume={"clarification": clarification}),
        config,
    )

    assert len(fake_llm.calls) == 1
    assert resumed["clarification"] == clarification
    assert resumed["question"] == f"My C++ code does not work.\n\n{clarification}"
    assert resumed["trace"][-1] == f"clarify: user replied ({len(clarification)} chars)"


@pytest.mark.parametrize(
    ("resume", "expected_mode", "expected_trace"),
    [
        (
            {"choice": "full"},
            "full_solution",
            "solution_gate: full solution confirmed",
        ),
        ({"choice": "hint"}, "hint", "solution_gate: hint selected"),
        ({"choice": "unknown"}, "hint", "solution_gate: defaulted to a hint"),
    ],
)
def test_solution_gate_pause_resumes_safely(
    fake_llm,
    resume,
    expected_mode,
    expected_trace,
):
    graph = _single_node_graph("solution_gate", solution_gate_node)
    config = {"configurable": {"thread_id": "solution-gate-test"}}
    initial = {
        "question": "Can you solve this problem?",
        "current_problem": "Find the shortest path.",
        "hint_level": 0,
        "help_mode": "full_solution",
    }

    pending = graph.invoke(initial, config)

    assert fake_llm.calls == []
    assert pending["help_mode"] == "full_solution"
    pause = graph.get_state(config).tasks[0].interrupts[0].value
    assert pause == {
        "kind": "solution_gate",
        "problem": "Find the shortest path.",
        "hint_level": 0,
    }

    resumed = graph.invoke(Command(resume=resume), config)

    assert resumed["help_mode"] == expected_mode
    assert resumed["trace"][-1] == expected_trace


# LangGraph itself rejects Command(resume={}) and Command(resume=None) before any node runs.
@pytest.mark.parametrize(
    "resume", [{"clarification": ""}, {"clarification": "   "}, {"clarification": 42}, "not a dict"]
)
def test_invalid_clarification_counts_as_empty_and_keeps_the_question(resume):
    graph = _single_node_graph("ask_user", ask_user_node)
    config = {"configurable": {"thread_id": "invalid-clarification"}}
    graph.invoke({"question": "My code is broken.", "clarifying_question": "Which error?"}, config)

    resumed = graph.invoke(Command(resume=resume), config)

    assert resumed["clarification"] == ""
    assert resumed["question"] == "My code is broken."
    assert resumed["trace"][-1] == "clarify: no usable reply (treated as empty)"


def test_full_graph_never_clarifies_twice_even_after_an_empty_reply(fake_llm, fake_retriever):
    """router -> clarify -> pause -> empty reply -> router must route on, not ask again."""
    from fakes import rewrite_replies

    from agentic_rag.graph.builder import build_graph
    from agentic_rag.graph.checkpoint import get_pending, graph_config
    from agentic_rag.graph.schemas import RouterResult

    clarify = RouterResult(route="clarify", help_mode="debug", complexity="simple",
                           is_follow_up=False, confidence=0.9, reason="no code")
    fake_llm.set([clarify, AIMessage(content="Which error do you see?"), clarify, *rewrite_replies()])
    graph = build_graph(checkpointer=MemorySaver())
    config = graph_config("empty-reply")

    graph.invoke({"question": "My code doesn't work"}, config)
    result = graph.invoke(Command(resume={"clarification": ""}), config)

    routers = [line for line in result["trace"] if line.startswith("router:")]
    assert routers[-1].startswith("router: retrieve")
    assert "already clarified" in routers[-1]
    assert get_pending(graph, "empty-reply")["kind"] == "review"
    graph.invoke(Command(resume={"action": "approve"}), config)
    assert get_pending(graph, "empty-reply") is None
