"""Pipeline 1 integration: config (1.1) + contract and stubs (1.2) + fakes (1.3).

The graph must run end to end on the fakes. Each turn scripts the router's RouterResult and,
because the fake retriever finds nothing, one reply per query rewrite (4.3).
A conversation thread must start every new question with a fresh trace while keeping its
tutoring memory.
"""
from fakes import rewrite_replies
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from agentic_rag.graph.builder import build_graph
from agentic_rag.graph.checkpoint import get_pending, graph_config
from agentic_rag.graph.names import DELIVER, ROUTER
from agentic_rag.graph.schemas import RouterResult
from agentic_rag.graph.state import new_turn_input


def router_says(help_mode: str, is_follow_up: bool = False) -> RouterResult:
    return RouterResult(route="retrieve", help_mode=help_mode, complexity="simple",
                        is_follow_up=is_follow_up, confidence=0.95, reason="test")


def test_graph_runs_end_to_end_on_the_fakes(fake_llm, fake_retriever):
    fake_llm.set([router_says("explain"), *rewrite_replies()])

    graph = build_graph(checkpointer=MemorySaver())
    result = graph.invoke(new_turn_input("Explain binary search"), graph_config("student-1"))

    assert result["trace"][0].startswith(f"{ROUTER}:")
    assert get_pending(graph, "student-1")["kind"] == "review"
    result = graph.invoke(Command(resume={"action": "approve"}), graph_config("student-1"))
    assert result["trace"][-1].startswith(f"{DELIVER}:")
    assert len(fake_llm.calls) == 1 + len(rewrite_replies())  # the router, then each rewrite
    assert fake_retriever.calls


def test_new_question_in_same_thread_starts_fresh_trace_and_keeps_memory(
    fake_llm,
    fake_retriever,
):
    fake_llm.set([router_says("hint"), *rewrite_replies(), router_says("hint", is_follow_up=True),
                  *rewrite_replies()])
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
