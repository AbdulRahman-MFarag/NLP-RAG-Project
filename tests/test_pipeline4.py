"""Pipeline 4 integration: router -> retrieve -> grade_docs -> rewrite loop -> generate (stages 4.1-4.3).

Runs the real compiled graph on the fakes. The 5.3 answer grader is still a stub that always
fails, which would send every run back into rewrite through the answer loop; here it is replaced
by a passing grader so these tests measure the retrieval loop alone.
"""

import pytest
from fakes import make_chunk
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from agentic_rag.config import settings
from agentic_rag.graph import builder
from agentic_rag.graph.checkpoint import graph_config
from agentic_rag.graph.schemas import DocGrade, RouterResult
from agentic_rag.graph.state import new_turn_input

ROUTER = RouterResult(route="retrieve", help_mode="explain", complexity="simple",
                      is_follow_up=False, confidence=0.95, reason="test")
DOCUMENTS = [
    make_chunk("A dangling pointer points to freed memory.", chunk_index=0),
    make_chunk("Swing builds Java desktop GUIs.", chunk_index=1),
]


def grades(relevant: bool) -> list[DocGrade]:
    """One grade per retrieved document, all relevant or all not."""
    reason = "covers the concept" if relevant else "off topic"
    return [DocGrade(relevant=relevant, score=float(relevant), reason=reason) for _ in DOCUMENTS]


def passing_answer_grade(state) -> dict:
    return {
        "answer_grade": {"passed": True, "score": 1.0, "grounded": True, "answers_question": True,
                         "leak": None, "compiles": None, "reason": ""},
        "trace": ["grade_answer: passed (test)"],
    }


@pytest.fixture
def run_turn(monkeypatch, fake_llm, fake_retriever):
    """Script the LLM, run one question through the real graph and return the final state."""
    monkeypatch.setattr(builder, "grade_answer_node", passing_answer_grade)
    fake_retriever.set(DOCUMENTS)

    def run(responses: list) -> dict:
        fake_llm.set([ROUTER, *responses])
        graph = builder.build_graph(checkpointer=MemorySaver())
        result = graph.invoke(new_turn_input("What is a dangling pointer?"), graph_config("t"))
        assert fake_llm.responses == [], "every scripted response must be used"
        return result

    return run


def rewrite_lines(result: dict) -> list[str]:
    return [line for line in result["trace"] if line.startswith("rewrite #")]


def test_relevant_documents_go_straight_to_generate(run_turn, fake_retriever):
    result = run_turn(grades(True))

    assert rewrite_lines(result) == []
    assert result["retry_count"] == 0
    assert result["low_confidence"] is False
    assert len(fake_retriever.calls) == 1
    assert any(line.startswith("generate:") for line in result["trace"])


def test_one_failure_then_relevant_means_one_rewrite(run_turn, fake_retriever):
    result = run_turn([*grades(False), AIMessage(content="dangling pointer freed memory"), *grades(True)])

    assert rewrite_lines(result) == ['rewrite #1: "dangling pointer freed memory"']
    assert result["retry_count"] == 1
    assert result["low_confidence"] is False
    assert fake_retriever.calls[1]["query"] == "dangling pointer freed memory"


def test_failing_every_time_stops_after_max_retries_with_low_confidence(run_turn, fake_retriever):
    responses = [*grades(False)]
    for attempt in range(1, settings.max_retries + 1):
        responses += [AIMessage(content=f"query {attempt}"), *grades(False)]

    result = run_turn(responses)

    assert len(rewrite_lines(result)) == settings.max_retries
    assert result["retry_count"] == settings.max_retries
    assert result["low_confidence"] is True
    assert len(fake_retriever.calls) == settings.max_retries + 1
    assert [call["query"] for call in fake_retriever.calls[1:]] == [
        f"query {attempt}" for attempt in range(1, settings.max_retries + 1)
    ]
    trace_nodes = [line.split(":")[0].split(" ")[0] for line in result["trace"]]
    assert trace_nodes.index("generate") > max(i for i, n in enumerate(trace_nodes) if n == "grade_docs")


def test_the_question_itself_is_never_rewritten(run_turn):
    result = run_turn([*grades(False), AIMessage(content="dangling pointer freed memory"), *grades(True)])

    assert result["question"] == "What is a dangling pointer?"
    assert result["search_query"] == "dangling pointer freed memory"
