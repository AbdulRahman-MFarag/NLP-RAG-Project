"""Build the agentic tutoring graph from its node stubs."""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agentic_rag.graph import names
from agentic_rag.graph.checkpoint import get_checkpointer
from agentic_rag.graph.nodes.baseline import (
    baseline_generate_node,
    baseline_retrieve_node,
)
from agentic_rag.graph.edges import (
    route_after_answer,
    route_after_docs,
    route_after_review,
    route_after_router,
)
from agentic_rag.graph.nodes.chat import chat_node
from agentic_rag.graph.nodes.check_code import check_code_node
from agentic_rag.graph.nodes.clarify import ask_user_node, make_clarifying_question_node
from agentic_rag.graph.nodes.deliver import deliver_node
from agentic_rag.graph.nodes.generate import generate_node
from agentic_rag.graph.nodes.grade_answer import grade_answer_node
from agentic_rag.graph.nodes.grade_docs import grade_docs_node
from agentic_rag.graph.nodes.retrieve import retrieve_node
from agentic_rag.graph.nodes.review import review_node
from agentic_rag.graph.nodes.rewrite import rewrite_node
from agentic_rag.graph.nodes.router import router_node
from agentic_rag.graph.nodes.solution_gate import solution_gate_node
from agentic_rag.graph.state import GraphState


def build_baseline_graph() -> CompiledStateGraph:
    graph = StateGraph(GraphState)
    graph.add_node("retrieve", baseline_retrieve_node)
    graph.add_node("baseline_generate", baseline_generate_node)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "baseline_generate")
    graph.add_edge("baseline_generate", END)
    return graph.compile()


def build_graph(
    checkpointer: BaseCheckpointSaver | None = None,
) -> CompiledStateGraph:
    """The tutoring graph. Without a checkpointer it saves threads in SQLite (settings.checkpoint_path).

    Every invoke then needs graph_config(thread_id); tests pass MemorySaver() explicitly.
    """
    if checkpointer is None:
        checkpointer = get_checkpointer("sqlite")
    graph = StateGraph(GraphState)
    nodes = {
        names.ROUTER: router_node,
        names.CHAT: chat_node,
        names.MAKE_CLARIFYING_QUESTION: make_clarifying_question_node,
        names.ASK_USER: ask_user_node,
        names.SOLUTION_GATE: solution_gate_node,
        names.RETRIEVE: retrieve_node,
        names.GRADE_DOCS: grade_docs_node,
        names.REWRITE: rewrite_node,
        names.GENERATE: generate_node,
        names.CHECK_CODE: check_code_node,
        names.GRADE_ANSWER: grade_answer_node,
        names.REVIEW: review_node,
        names.DELIVER: deliver_node,
    }
    for name, node in nodes.items():
        graph.add_node(name, node)

    graph.add_edge(START, names.ROUTER)
    graph.add_conditional_edges(names.ROUTER, route_after_router)
    graph.add_edge(names.CHAT, END)
    graph.add_edge(names.MAKE_CLARIFYING_QUESTION, names.ASK_USER)
    graph.add_edge(names.ASK_USER, names.ROUTER)
    graph.add_edge(names.SOLUTION_GATE, names.RETRIEVE)
    graph.add_edge(names.RETRIEVE, names.GRADE_DOCS)
    graph.add_conditional_edges(names.GRADE_DOCS, route_after_docs)
    graph.add_edge(names.REWRITE, names.RETRIEVE)
    graph.add_edge(names.GENERATE, names.CHECK_CODE)
    graph.add_edge(names.CHECK_CODE, names.GRADE_ANSWER)
    graph.add_conditional_edges(names.GRADE_ANSWER, route_after_answer)
    graph.add_conditional_edges(names.REVIEW, route_after_review)
    graph.add_edge(names.DELIVER, END)

    return graph.compile(checkpointer=checkpointer)
