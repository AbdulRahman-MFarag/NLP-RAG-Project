"""Generate clarification questions and pause for the student's response."""

from collections.abc import Mapping

from langgraph.types import interrupt

from agentic_rag import llm
from agentic_rag.graph.payloads import ClarificationPayload
from agentic_rag.graph.prompts.clarify import CLARIFY_PROMPT
from agentic_rag.graph.state import GraphState


def make_clarifying_question_node(state: GraphState) -> dict:
    response = llm.get_llm("generator").invoke(
        CLARIFY_PROMPT.format(question=state["question"])
    )
    if not isinstance(response.content, str):
        raise TypeError("Clarification model returned non-text content.")
    clarifying_question = response.content.strip()
    if not clarifying_question:
        raise ValueError("Clarification model returned an empty question.")
    return {
        "clarifying_question": clarifying_question,
        "trace": [f"clarify: question generated ({len(clarifying_question)} chars)"],
    }


def ask_user_node(state: GraphState) -> dict:
    payload: ClarificationPayload = {
        "kind": "clarification",
        "question": state["question"],
        "clarifying_question": state["clarifying_question"],
    }
    response = interrupt(payload)
    clarification = response.get("clarification") if isinstance(response, Mapping) else None
    clarification = clarification.strip() if isinstance(clarification, str) else ""
    if not clarification:
        # CONTRACT.md section 5: an invalid resume counts as an empty clarification. The router
        # sees that a clarifying question was already asked this turn and does not ask again.
        return {"clarification": "", "trace": ["clarify: no usable reply (treated as empty)"]}
    return {
        "clarification": clarification,
        "question": f"{state['question']}\n\n{clarification}",
        "trace": [f"clarify: user replied ({len(clarification)} chars)"],
    }
