"""Router node (stage 3.1): routes, help modes, guards, code extraction, hint ladder and the edge."""

import pytest

from agentic_rag.config import settings
from agentic_rag.graph import names
from agentic_rag.graph.edges import route_after_router
from agentic_rag.graph.nodes.router import extract_code, router_node
from agentic_rag.graph.schemas import RouterResult

FENCE = "`" * 3
CODE = "int main() {\n    int x = 0;\n    return x / 0;\n}"
QUESTION_WITH_CODE = f"Why does this crash?\n{FENCE}cpp\n{CODE}\n{FENCE}"


def router_says(route="retrieve", help_mode="explain", confidence=0.95, is_follow_up=False,
                complexity="simple") -> RouterResult:
    return RouterResult(route=route, help_mode=help_mode, complexity=complexity,
                        is_follow_up=is_follow_up, confidence=confidence, reason="test")


def run(fake_llm, result: RouterResult, question="Explain binary search.", **state) -> dict:
    """Run the router once with a scripted LLM result; return the full state after the node."""
    fake_llm.set([result])
    full_state = {"question": question, **state}
    return {**full_state, **router_node(full_state)}


# ---------------------------------------------------------------- routes and help modes

@pytest.mark.parametrize(
    ("route", "next_node"),
    [
        ("chat", names.CHAT),
        ("out_of_scope", names.CHAT),
        ("clarify", names.MAKE_CLARIFYING_QUESTION),
        ("retrieve", names.RETRIEVE),
    ],
)
def test_each_route_reaches_its_node(fake_llm, route, next_node):
    state = run(fake_llm, router_says(route=route))

    assert state["route"] == route
    assert route_after_router(state) == next_node


@pytest.mark.parametrize("help_mode", ["explain", "hint", "full_solution", "debug"])
def test_each_help_mode_is_kept(fake_llm, help_mode):
    state = run(fake_llm, router_says(help_mode=help_mode), question=QUESTION_WITH_CODE)

    assert state["route"] == "retrieve"
    assert state["help_mode"] == help_mode


# ---------------------------------------------------------------- guards

def test_low_confidence_retrieve_becomes_clarify(fake_llm):
    low = settings.router_confidence_threshold - 0.01

    state = run(fake_llm, router_says(confidence=low))

    assert state["route"] == "clarify"
    assert "low confidence" in state["trace"][0]


def test_confidence_at_the_threshold_still_retrieves(fake_llm):
    state = run(fake_llm, router_says(confidence=settings.router_confidence_threshold))

    assert state["route"] == "retrieve"


def test_low_confidence_chat_is_not_changed(fake_llm):
    state = run(fake_llm, router_says(route="chat", confidence=0.1))

    assert state["route"] == "chat"


def test_debug_without_code_becomes_clarify(fake_llm):
    state = run(fake_llm, router_says(help_mode="debug"), question="My code crashes, fix it.")

    assert state["route"] == "clarify"
    assert "debug without code" in state["trace"][0]


def test_never_clarifies_twice_in_one_turn(fake_llm):
    state = run(fake_llm, router_says(route="clarify"), clarification="It is the two-sum problem.")

    assert state["route"] == "retrieve"
    assert "already clarified" in state["trace"][0]


def test_low_confidence_after_a_clarification_still_retrieves(fake_llm):
    state = run(fake_llm, router_says(confidence=0.1), clarification="Here is my code.")

    assert state["route"] == "retrieve"


# ---------------------------------------------------------------- code extraction

def test_code_block_is_moved_to_student_code_and_hidden_from_the_router(fake_llm):
    state = run(fake_llm, router_says(help_mode="debug"), question=QUESTION_WITH_CODE)

    prompt = fake_llm.calls[0]
    assert state["student_code"] == CODE
    assert "<code omitted, 4 lines>" in prompt
    assert "Code attached: yes, 4 lines" in prompt
    assert "return x / 0" not in prompt
    assert state["route"] == "retrieve"


def test_several_code_blocks_are_joined_and_text_outside_them_is_kept():
    question = f"First:\n{FENCE}\na();\n{FENCE}\nthen\n{FENCE}cpp\nb();\nc();\n{FENCE}\ndone"

    text, code = extract_code(question)

    assert code == "a();\n\nb();\nc();"
    assert text == "First:\n<code omitted, 1 lines>\nthen\n<code omitted, 2 lines>\ndone"


def test_question_without_code_is_unchanged():
    assert extract_code("Explain heaps.") == ("Explain heaps.", "")


# ---------------------------------------------------------------- hint ladder

def test_new_problem_resets_the_hint_ladder(fake_llm):
    state = run(fake_llm, router_says(help_mode="hint"), question="Hint for two-sum?",
                current_problem="Old problem", hint_level=2)

    assert state["current_problem"] == "Hint for two-sum?"
    assert state["hint_level"] == 0
    assert state["is_follow_up"] is False


def test_follow_up_keeps_the_problem_and_hint_level(fake_llm):
    state = run(fake_llm, router_says(help_mode="hint", is_follow_up=True), question="another hint",
                current_problem="Hint for two-sum?", hint_level=1)

    assert state["current_problem"] == "Hint for two-sum?"
    assert state["hint_level"] == 1
    assert state["trace"][0] == "router: retrieve/hint (0.95, follow-up, hint 1)"


def test_follow_up_without_a_current_problem_starts_a_new_one(fake_llm):
    state = run(fake_llm, router_says(help_mode="hint", is_follow_up=True), question="another hint")

    assert state["is_follow_up"] is False
    assert state["current_problem"] == "another hint"


def test_chat_turn_does_not_reset_the_ladder(fake_llm):
    state = run(fake_llm, router_says(route="chat"), question="thanks!",
                current_problem="Hint for two-sum?", hint_level=2)

    assert state["current_problem"] == "Hint for two-sum?"
    assert state["hint_level"] == 2


def test_hints_exhausted_switches_to_full_solution_without_the_gate(fake_llm):
    state = run(fake_llm, router_says(help_mode="hint", is_follow_up=True), question="one more hint",
                current_problem="Hint for two-sum?", hint_level=settings.max_hint_level)

    assert state["help_mode"] == "full_solution"
    assert "hints exhausted" in state["trace"][0]
    assert route_after_router(state) == names.RETRIEVE  # the student earned it: no gate


def test_full_solution_for_a_new_problem_goes_through_the_gate(fake_llm):
    state = run(fake_llm, router_says(help_mode="full_solution"), question="Full code for two-sum")

    assert route_after_router(state) == names.SOLUTION_GATE


# ---------------------------------------------------------------- prompt and trace

def test_prompt_shows_the_conversation_state(fake_llm):
    run(fake_llm, router_says(), question="another hint", current_problem="Two-sum", hint_level=2)

    prompt = fake_llm.calls[0]
    assert "Current problem: Two-sum" in prompt
    assert f"Hints already given for it: 2 of {settings.max_hint_level}" in prompt


def test_trace_line_for_a_simple_route(fake_llm):
    state = run(fake_llm, router_says(route="out_of_scope", confidence=0.9))

    assert state["trace"] == ["router: out_of_scope (0.90)"]


def test_never_clarifies_twice_when_the_reply_came_back_empty(fake_llm):
    state = run(fake_llm, router_says(route="clarify"), clarifying_question="Which error do you see?",
                clarification="")

    assert state["route"] == "retrieve"
    assert "already clarified" in state["trace"][0]
