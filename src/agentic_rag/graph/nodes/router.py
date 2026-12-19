"""Router node (stage 3.1): classify the question, then apply the rules that must never fail in code.

Decision record: docs/decisions/3.1-router.md.
"""

import re

from agentic_rag import llm
from agentic_rag.config import settings
from agentic_rag.graph.prompts.router import ROUTER_PROMPT
from agentic_rag.graph.schemas import RouterResult
from agentic_rag.graph.state import GraphState

# A fenced code block: ``` plus an optional language, then everything up to the closing ```.
CODE_BLOCK = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)


def extract_code(question: str) -> tuple[str, str]:
    """Split the question into (text for the router, student code).

    Every fenced block is moved into the student code and replaced by "<code omitted, N lines>",
    so the router reads less and is not distracted by the code itself.
    """
    blocks = []

    def omit(match: re.Match) -> str:
        code = match.group(1).strip("\n")
        blocks.append(code)
        return f"<code omitted, {len(code.splitlines())} lines>"

    text_for_router = CODE_BLOCK.sub(omit, question)
    return text_for_router, "\n\n".join(blocks)


def apply_guards(result: RouterResult, student_code: str, already_clarified: bool) -> tuple[str, list[str]]:
    """Return the final route and a note for every guard that changed it."""
    route = result.route
    notes = []
    if route == "retrieve" and result.confidence < settings.router_confidence_threshold:
        route = "clarify"
        notes.append("low confidence")
    if route == "retrieve" and result.help_mode == "debug" and not student_code:
        route = "clarify"
        notes.append("debug without code")
    if route == "clarify" and already_clarified:
        route = "retrieve"  # the student already answered one clarifying question this turn
        notes.append("already clarified")
    return route, notes


def router_node(state: GraphState) -> dict:
    """Route the question; keep the hint ladder for follow-ups and reset it for a new problem."""
    question = state["question"]
    text_for_router, student_code = extract_code(question)
    current_problem = state.get("current_problem", "")
    hint_level = state.get("hint_level", 0)

    prompt = ROUTER_PROMPT.format(
        question=text_for_router,
        code_attached=f"yes, {len(student_code.splitlines())} lines" if student_code else "no",
        current_problem=current_problem or "(none)",
        hint_level=hint_level,
        max_hint_level=settings.max_hint_level,
    )
    result: RouterResult = llm.get_llm("router").with_structured_output(RouterResult).invoke(prompt)

    # A clarifying question was asked this turn, even if the reply came back empty or invalid.
    already_clarified = bool(state.get("clarification") or state.get("clarifying_question"))
    route, notes = apply_guards(result, student_code, already_clarified)
    help_mode = result.help_mode
    is_follow_up = result.is_follow_up and bool(current_problem)  # nothing to follow up on otherwise

    # Hint ladder. Only a retrieve turn starts a new problem: "thanks!" must not reset the ladder.
    if route == "retrieve" and not is_follow_up:
        current_problem = question
        hint_level = 0
    if route == "retrieve" and help_mode == "hint" and hint_level >= settings.max_hint_level:
        help_mode = "full_solution"
        notes.append("hints exhausted")

    return {
        "route": route,
        "route_confidence": result.confidence,
        "help_mode": help_mode,
        "complexity": result.complexity,
        "is_follow_up": is_follow_up,
        "student_code": student_code,
        "current_problem": current_problem,
        "hint_level": hint_level,
        "trace": [trace_line(route, help_mode, result.confidence, is_follow_up, hint_level, notes)],
    }


def trace_line(
    route: str, help_mode: str, confidence: float, is_follow_up: bool, hint_level: int, notes: list[str]
) -> str:
    """One trace line, e.g. "router: retrieve/hint (0.91, follow-up, hint 1)"."""
    label = f"{route}/{help_mode}" if route == "retrieve" else route
    details = [f"{confidence:.2f}"]
    if is_follow_up:
        details.append("follow-up")
    if route == "retrieve" and help_mode == "hint":
        details.append(f"hint {hint_level}")
    details.extend(notes)
    return f"router: {label} ({', '.join(details)})"
