"""Conditional graph routing functions."""

from agentic_rag.config import settings
from agentic_rag.graph import names
from agentic_rag.graph.state import GraphState


def route_after_router(state: GraphState) -> str:
    route = state.get("route")
    if route in ("chat", "out_of_scope"):
        return names.CHAT
    if route == "clarify":
        return names.MAKE_CLARIFYING_QUESTION
    if state.get("help_mode") == "full_solution" and state.get("hint_level", 0) == 0:
        return names.SOLUTION_GATE
    return names.RETRIEVE


def route_after_docs(state: GraphState) -> str:
    grade = state.get("doc_grade", {})
    if grade.get("passed", False):
        return names.GENERATE
    if state.get("retry_count", 0) < settings.max_retries:
        return names.REWRITE
    return names.GENERATE


def route_after_answer(state: GraphState) -> str:
    grade = state.get("answer_grade", {})
    if not grade.get("passed", False) and state.get("retry_count", 0) < settings.max_retries:
        return names.REWRITE
    if state.get("help_mode") in ("full_solution", "debug") or settings.review_all_answers:
        return names.REVIEW
    return names.DELIVER


def route_after_review(state: GraphState) -> str:
    return names.REWRITE if state.get("review_decision") == "revise" else names.DELIVER
