"""Pipeline 5 integration: generate -> check_code -> grade_answer -> rewrite / review / deliver (5.1-5.3).

Runs the real compiled graph on the fakes, with the real g++ syntax check (5.2) where code matters.
"""

import shutil

import pytest
from fakes import as_text, make_chunk
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from agentic_rag.config import settings
from agentic_rag.graph.builder import build_graph
from agentic_rag.graph.checkpoint import get_pending, graph_config
from agentic_rag.graph.schemas import AnswerGrade, DocGrade, RouterResult
from agentic_rag.graph.state import new_turn_input

FENCE = "`" * 3
RELEVANT = DocGrade(relevant=True, score=1.0, reason="covers it")
GOOD = AnswerGrade(grounded=True, answers_question=True, leak=False, score=0.9, reason="")
UNGROUNDED = AnswerGrade(grounded=False, answers_question=True, leak=None, score=0.2,
                         reason="claims O(1) but [1] says O(log n)")
LEAKY_HINT = "Here is the idea:\n" + FENCE + "cpp\n" + "\n".join(f"int step{n} = {n};" for n in range(8)) + "\n" + FENCE
BROKEN_PROGRAM = f"{FENCE}cpp\n#include <iostream>\nint main() {{\n    std::cout << 1\n    return 0;\n}}\n{FENCE}"
WORKING_PROGRAM = f"{FENCE}cpp\n#include <iostream>\nint main() {{\n    std::cout << 1;\n    return 0;\n}}\n{FENCE}"
needs_compiler = pytest.mark.skipif(shutil.which(settings.cpp_compiler) is None, reason="needs g++")


def router_says(help_mode: str) -> RouterResult:
    return RouterResult(route="retrieve", help_mode=help_mode, complexity="simple",
                        is_follow_up=False, confidence=0.95, reason="test")


def set_review_all(value: bool):
    object.__setattr__(settings, "review_all_answers", value)


@pytest.fixture
def graph(fake_llm, fake_retriever):
    """The real graph over one retrieved document; review_all_answers restored afterwards."""
    fake_retriever.set([make_chunk("Binary search runs in O(log n).", title="CPH")])
    original = settings.review_all_answers
    yield build_graph(checkpointer=MemorySaver())
    set_review_all(original)


def trace_of(result: dict, prefix: str) -> list[str]:
    return [line for line in result["trace"] if line.startswith(prefix)]


def test_leaked_hint_is_rewritten_and_the_clean_hint_is_delivered(graph, fake_llm):
    set_review_all(False)
    fake_llm.set([
        router_says("hint"),
        RELEVANT, AIMessage(content=LEAKY_HINT), GOOD,     # leaks: an 8-line C++ block
        AIMessage(content="binary search halving idea"),  # rewrite
        RELEVANT, AIMessage(content="Think about halving the range each step."), GOOD,
    ])

    result = graph.invoke(new_turn_input("Hint for binary search?"), graph_config("leak"))

    assert len(trace_of(result, "rewrite #")) == 1
    assert "leak=yes" in trace_of(result, "grade_answer:")[0]
    assert result["answer"] == "Think about halving the range each step."
    assert result["trace"][-1].startswith("deliver:")
    assert result["hint_level"] == 1
    assert fake_llm.responses == []


@needs_compiler
def test_code_that_does_not_compile_is_rewritten_then_reviewed(graph, fake_llm):
    """The plan's journey 3: gate -> full -> compile error -> rewrite -> compiles -> TA review."""
    fake_llm.set([
        router_says("full_solution"),
        RELEVANT, AIMessage(content=BROKEN_PROGRAM), GOOD,
        AIMessage(content="binary search C++ program"),   # rewrite
        RELEVANT, AIMessage(content=WORKING_PROGRAM), GOOD,
    ])
    config = graph_config("compile")

    graph.invoke(new_turn_input("Give me the full binary search code"), config)
    assert get_pending(graph, "compile")["kind"] == "solution_gate"
    result = graph.invoke(Command(resume={"choice": "full"}), config)

    assert get_pending(graph, "compile")["kind"] == "review"
    assert [line.split(" ", 1)[1].split(" (")[0] for line in trace_of(result, "check_code:")] == ["1 errors", "ok"]
    assert len(trace_of(result, "rewrite #")) == 1
    generate_prompts = [as_text(call) for call in fake_llm.calls if "complete, compilable" in as_text(call)]
    assert len(generate_prompts) == 2
    assert "Your previous attempt was rejected because" in generate_prompts[1]
    assert "error" in generate_prompts[1].split("rejected because", 1)[1].lower()


@pytest.mark.parametrize(("review_all", "last_node"), [(False, "deliver"), (True, "review")])
def test_failing_every_time_ends_with_low_confidence(graph, fake_llm, review_all, last_node):
    set_review_all(review_all)
    responses = [router_says("explain"), RELEVANT, AIMessage(content="answer 0"), UNGROUNDED]
    for attempt in range(1, settings.max_retries + 1):
        responses += [AIMessage(content=f"query {attempt}"), RELEVANT, AIMessage(content=f"answer {attempt}"),
                      UNGROUNDED]
    fake_llm.set(responses)
    thread = f"fail-{review_all}"

    result = graph.invoke(new_turn_input("How fast is binary search?"), graph_config(thread))

    assert len(trace_of(result, "rewrite #")) == settings.max_retries
    assert result["low_confidence"] is True
    assert result["answer_grade"]["passed"] is False
    if last_node == "review":
        assert get_pending(graph, thread)["kind"] == "review"
    else:
        assert result["trace"][-1].startswith("deliver:")
    assert fake_llm.responses == []
