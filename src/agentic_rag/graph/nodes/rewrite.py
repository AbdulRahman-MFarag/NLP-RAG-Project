"""Query rewriter (stage 4.3): turn a failed search into a better one and spend one retry.

The retrieval loop, the answer loop and TA review all come back here, so the failure reasons are
read from whichever of them failed. Decision record: docs/decisions/4.3-rewrite-loop.md.
"""

from agentic_rag import llm
from agentic_rag.graph.nodes.retrieve import build_retrieval_query
from agentic_rag.graph.prompts.rewrite import REWRITE_PROMPT
from agentic_rag.graph.state import GraphState

MAX_QUERY_CHARACTERS = 300


def failure_reasons(state: GraphState) -> list[str]:
    """Why the last attempt failed: only the checks that actually failed, labelled by source."""
    reasons = []
    doc_grade = state.get("doc_grade") or {}
    if doc_grade and not doc_grade.get("passed", False):
        reasons.append(f"Documents were not relevant: {doc_grade.get('reason') or 'no reason given'}")
    answer_grade = state.get("answer_grade") or {}
    if answer_grade and not answer_grade.get("passed", False):
        reasons.append(f"The answer failed its check: {answer_grade.get('reason') or 'no reason given'}")
    if state.get("reviewer_feedback"):
        reasons.append(f"The teaching assistant asked for changes: {state['reviewer_feedback']}")
    return reasons or ["No reason recorded."]


def clean_query(text: str) -> str:
    """First non-empty line of the model's reply, without surrounding quotes, capped in length."""
    for line in text.splitlines():
        line = line.strip().strip("\"'`").strip()
        if line:
            return line[:MAX_QUERY_CHARACTERS]
    return ""


def rewrite_node(state: GraphState) -> dict:
    """Write a new search_query (never touching question) and increment retry_count."""
    previous_query = build_retrieval_query(state)  # exactly what retrieve searched for last time
    prompt = REWRITE_PROMPT.format(
        question=state["question"],
        current_problem=state.get("current_problem") or "(none)",
        help_mode=state.get("help_mode") or "explain",
        previous_query=previous_query,
        failure_reasons="\n".join(f"- {reason}" for reason in failure_reasons(state)),
    )
    reply = llm.get_llm("router").invoke(prompt)
    query = clean_query(str(reply.content)) or previous_query  # an empty reply keeps the old query
    retry_count = state.get("retry_count", 0) + 1
    return {
        "search_query": query,
        "retry_count": retry_count,
        "trace": [f'rewrite #{retry_count}: "{query}"'],
    }
