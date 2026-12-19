"""Checkpointer and thread lifecycle (stage 6.1)."""

import pytest
from fakes import rewrite_replies
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from typing_extensions import TypedDict

from agentic_rag.config import settings
from agentic_rag.graph.builder import build_graph
from agentic_rag.graph.checkpoint import get_checkpointer, get_pending, graph_config
from agentic_rag.graph.schemas import RouterResult
from agentic_rag.graph.state import new_turn_input


def router_says(is_follow_up: bool = False) -> RouterResult:
    return RouterResult(route="retrieve", help_mode="hint", complexity="simple",
                        is_follow_up=is_follow_up, confidence=0.95, reason="test")


@pytest.fixture
def checkpoint_path(tmp_path):
    """Point settings.checkpoint_path at a folder that does not exist yet."""
    path = tmp_path / "state" / "checkpoints.sqlite"
    original = settings.checkpoint_path
    object.__setattr__(settings, "checkpoint_path", str(path))
    yield path
    object.__setattr__(settings, "checkpoint_path", original)


@pytest.fixture
def open_connections():
    """Collect SQLite checkpointers and close them, so Windows can delete the temp files."""
    checkpointers = []
    yield checkpointers
    for checkpointer in checkpointers:
        checkpointer.conn.close()


def sqlite_graph(open_connections):
    graph = build_graph()  # the default checkpointer is SQLite
    open_connections.append(graph.checkpointer)
    return graph


# ---------------------------------------------------------------- the checkpointer

def test_memory_kind_gives_a_memory_saver():
    assert isinstance(get_checkpointer("memory"), MemorySaver)


def test_sqlite_kind_creates_the_folder(checkpoint_path, open_connections):
    checkpointer = get_checkpointer("sqlite")
    open_connections.append(checkpointer)

    assert isinstance(checkpointer, SqliteSaver)
    assert checkpoint_path.parent.is_dir()


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError, match="sqlite"):
        get_checkpointer("postgres")


def test_graph_config_selects_a_thread():
    assert graph_config("student-1") == {"configurable": {"thread_id": "student-1"}}


def test_build_graph_defaults_to_sqlite(checkpoint_path, open_connections):
    graph = sqlite_graph(open_connections)

    assert isinstance(graph.checkpointer, SqliteSaver)


# ---------------------------------------------------------------- thread lifecycle

def test_memory_persists_across_turns_and_the_trace_starts_fresh(
    checkpoint_path, open_connections, fake_llm, fake_retriever
):
    fake_llm.set([router_says(), *rewrite_replies(), router_says(is_follow_up=True), *rewrite_replies()])
    graph = sqlite_graph(open_connections)
    config = graph_config("student-1")

    graph.invoke(new_turn_input("Give me a hint for two sum"), config)
    second = graph.invoke(new_turn_input("another hint"), config)

    assert second["current_problem"] == "Give me a hint for two sum"
    assert second["question"] == "another hint"
    assert sum(line.startswith("router:") for line in second["trace"]) == 1


def test_memory_survives_a_restart(checkpoint_path, open_connections, fake_llm, fake_retriever):
    fake_llm.set([router_says(), *rewrite_replies()])
    before_restart = sqlite_graph(open_connections)
    before_restart.invoke(new_turn_input("Give me a hint for two sum"), graph_config("student-1"))
    before_restart.checkpointer.conn.close()
    open_connections.remove(before_restart.checkpointer)

    after_restart = sqlite_graph(open_connections)  # a new connection to the same file
    state = after_restart.get_state(graph_config("student-1")).values

    assert state["current_problem"] == "Give me a hint for two sum"


def test_threads_are_isolated(checkpoint_path, open_connections, fake_llm, fake_retriever):
    fake_llm.set([router_says(), *rewrite_replies(), router_says(), *rewrite_replies()])
    graph = sqlite_graph(open_connections)

    graph.invoke(new_turn_input("Hint for two sum"), graph_config("alice"))
    graph.invoke(new_turn_input("Hint for binary search"), graph_config("bob"))

    assert graph.get_state(graph_config("alice")).values["current_problem"] == "Hint for two sum"
    assert graph.get_state(graph_config("bob")).values["current_problem"] == "Hint for binary search"
    assert graph.get_state(graph_config("carol")).values == {}


# ---------------------------------------------------------------- get_pending

def test_get_pending_is_none_for_a_finished_and_an_unknown_thread(
    checkpoint_path, open_connections, fake_llm, fake_retriever
):
    fake_llm.set([router_says(), *rewrite_replies()])
    graph = sqlite_graph(open_connections)
    graph.invoke(new_turn_input("Hint for two sum"), graph_config("student-1"))

    assert get_pending(graph, "student-1")["kind"] == "review"
    graph.invoke(Command(resume={"action": "approve"}), graph_config("student-1"))
    assert get_pending(graph, "student-1") is None
    assert get_pending(graph, "never-used") is None


class GateState(TypedDict, total=False):
    choice: str


def gate_node(state: GateState) -> dict:
    answer = interrupt({"kind": "solution_gate", "problem": "two sum", "hint_level": 0})
    return {"choice": answer["choice"]}


def test_get_pending_returns_the_payload_until_the_thread_is_resumed():
    builder = StateGraph(GateState)
    builder.add_node("gate", gate_node)
    builder.add_edge(START, "gate")
    builder.add_edge("gate", END)
    graph = builder.compile(checkpointer=get_checkpointer("memory"))
    config = graph_config("student-1")

    graph.invoke({"choice": "not chosen yet"}, config)
    paused_on = get_pending(graph, "student-1")
    result = graph.invoke(Command(resume={"choice": "full"}), config)

    assert paused_on == {"kind": "solution_gate", "problem": "two sum", "hint_level": 0}
    assert result["choice"] == "full"
    assert get_pending(graph, "student-1") is None
