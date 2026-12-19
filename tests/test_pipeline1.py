"""Pipeline 1 integration: config (1.1) + contract and stubs (1.2) + fakes (1.3).

The graph must run end to end on the fakes. Since stage 3.1 the router is the one node that
calls a model, so each turn scripts exactly one RouterResult; the other nodes are still stubs.
A conversation thread must start every new question with a fresh trace while keeping its
tutoring memory.
"""
from langgraph.checkpoint.memory import MemorySaver

from agentic_rag.graph.builder import build_graph
from agentic_rag.graph.checkpoint import graph_config
from agentic_rag.graph.names import DELIVER, ROUTER
from agentic_rag.graph.schemas import RouterResult
from agentic_rag.graph.state import new_turn_input


def router_says(help_mode: str, is_follow_up: bool = False) -> RouterResult:
    return RouterResult(route="retrieve", help_mode=help_mode, complexity="simple",
                        is_follow_up=is_follow_up, confidence=0.95, reason="test")


def test_graph_runs_end_to_end_with_only_the_router_calling_a_model(fake_llm, fake_retriever):
    fake_llm.set([router_says("explain")])

    graph = build_graph(checkpointer=MemorySaver())
    result = graph.invoke(new_turn_input("Explain binary search"), graph_config("student-1"))

    assert result["trace"][0].startswith(f"{ROUTER}:")
    assert result["trace"][-1].startswith(f"{DELIVER}:")
    assert len(fake_llm.calls) == 1
    assert fake_retriever.calls


def test_new_question_in_same_thread_starts_fresh_trace_and_keeps_memory(
    fake_llm,
    fake_retriever,
):
    fake_llm.set([router_says("hint"), router_says("hint", is_follow_up=True)])
    graph = build_graph(checkpointer=MemorySaver())
    config = graph_config("student-1")

    graph.invoke(new_turn_input("Give me a hint for two sum"), config)
    fake_retriever.calls.clear()
    graph.update_state(config, {"current_problem": "two sum", "hint_level": 1})
    second = graph.invoke(new_turn_input("Another hint please"), config)

    assert sum(line.startswith(f"{ROUTER}:") for line in second["trace"]) == 1
    assert second["current_problem"] == "two sum"
    assert second["hint_level"] == 1
    assert fake_retriever.calls
