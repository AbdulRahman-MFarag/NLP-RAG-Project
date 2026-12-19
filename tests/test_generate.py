from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from agentic_rag.graph.nodes.generate import generate_node
from agentic_rag.graph.prompts.generate import EXPLAIN_PROMPT
from agentic_rag.graph.prompts.generate import FULL_SOLUTION_PROMPT
from agentic_rag.graph.prompts.generate import HINT_PROMPT
from agentic_rag.graph.prompts.generate import DEBUG_PROMPT
from fakes import as_text, make_chunk


def test_explain_prompt_requires_concept_example_mistake_and_citations():
    prompt = EXPLAIN_PROMPT.lower()

    assert "concept" in prompt
    assert "short c++ example" in prompt
    assert "common mistake" in prompt
    assert "inline [n] citations" in prompt


def test_hint_prompt_defines_progressive_levels_without_cpp_code():
    prompt = HINT_PROMPT.lower()

    assert "current hint level is {hint_level}" in prompt
    assert "concept or approach" in prompt
    assert "steps in words" in prompt
    assert "pseudocode" in prompt
    assert "never include c++ code" in prompt


def test_full_solution_prompt_requires_complete_cpp17_program_and_complexity():
    prompt = FULL_SOLUTION_PROMPT.lower()

    assert "complete, compilable c++17 program" in prompt
    assert "main" in prompt
    assert "comments" in prompt
    assert "time and space complexity" in prompt
    assert "inline [n] citations" in prompt


def test_debug_prompt_requires_bug_line_explanation_and_fixed_snippet():
    prompt = " ".join(DEBUG_PROMPT.lower().split())

    assert "{student_code}" in prompt
    assert "{error}" in prompt
    assert "identify the buggy line" in prompt
    assert "explain why it is wrong" in prompt
    assert "show the fixed snippet" in prompt


def test_generate_explain_uses_numbered_context_and_returns_source_metadata(fake_llm):
    document = make_chunk(
        "Binary search repeatedly halves a sorted search interval.",
        title="Searching",
        section="body",
        heading="Binary Search",
        page_start=8,
    )
    fake_llm.set([AIMessage(content="Binary search halves the interval. [1]")])

    result = generate_node(
        {
            "question": "Explain binary search.",
            "current_problem": "Binary search",
            "help_mode": "explain",
            "documents": [document],
        }
    )

    prompt = as_text(fake_llm.calls[0])
    assert "Current problem:\nBinary search" in prompt
    assert "Student question:\nExplain binary search." in prompt
    assert "[1] Searching › body\nBinary search repeatedly halves a sorted search interval." in prompt
    assert result == {
        "answer": "Binary search halves the interval. [1]",
        "sources": [
            {
                "n": 1,
                "chunk_id": "test-doc:0",
                "title": "Searching",
                "heading": "Binary Search",
                "section": "body",
                "source_id": "test-source",
                "doc_type": "book",
                "page_start": 8,
            }
        ],
        "trace": ["generate: explain, 1 sources"],
    }


def test_generate_numbers_multiple_documents_in_source_order(fake_llm):
    documents = [
        make_chunk("First passage.", title="Book A", chunk_index=0),
        make_chunk("Second passage.", title="Book B", chunk_index=1),
    ]
    fake_llm.set([AIMessage(content="A grounded answer. [1][2]")])

    result = generate_node(
        {
            "question": "Explain the concept.",
            "help_mode": "explain",
            "documents": documents,
        }
    )

    prompt = as_text(fake_llm.calls[0])
    assert "[1] Book A › body\nFirst passage." in prompt
    assert "[2] Book B › body\nSecond passage." in prompt
    assert [source["n"] for source in result["sources"]] == [1, 2]


def test_generate_hint_uses_requested_hint_level_and_forbids_cpp_code(fake_llm):
    document = make_chunk("Binary search halves the interval.")
    fake_llm.set([AIMessage(content="Look at how the search interval changes.")])

    result = generate_node(
        {
            "question": "Can I have another hint?",
            "current_problem": "Binary search",
            "help_mode": "hint",
            "hint_level": 1,
            "documents": [document],
        }
    )

    prompt = as_text(fake_llm.calls[0])
    assert "current hint level is 1" in prompt.lower()
    assert "never include c++ code" in prompt.lower()
    assert "algorithm's steps in words" in prompt.lower()
    assert result["answer"] == "Look at how the search interval changes."
    assert result["trace"] == ["generate: hint (level 1), 1 sources"]


def test_generate_hint_rejects_levels_outside_supported_ladder(fake_llm):
    with pytest.raises(ValueError, match="level from 0 to 2"):
        generate_node(
            {
                "question": "Can I have another hint?",
                "help_mode": "hint",
                "hint_level": 3,
                "documents": [make_chunk("Relevant context.")],
            }
        )

    assert fake_llm.calls == []


def test_generate_rejects_documents_without_source_metadata(fake_llm):
    with pytest.raises(ValueError, match="Retrieved document 1 is missing metadata"):
        generate_node(
            {
                "question": "Explain the concept.",
                "help_mode": "explain",
                "documents": [Document(page_content="Unlabeled text.", metadata={})],
            }
        )

    assert fake_llm.calls == []


def test_generate_rejects_non_text_model_output(fake_llm):
    fake_llm.set([SimpleNamespace(content=[{"type": "image"}])])

    with pytest.raises(TypeError, match="non-text content"):
        generate_node(
            {
                "question": "Explain the concept.",
                "help_mode": "explain",
                "documents": [make_chunk("Relevant context.")],
            }
        )


def test_generate_rejects_empty_model_response(fake_llm):
    fake_llm.set([AIMessage(content=" \n\t ")])

    with pytest.raises(ValueError, match="empty response"):
        generate_node(
            {
                "question": "Explain the concept.",
                "help_mode": "explain",
                "documents": [make_chunk("Relevant context.")],
            }
        )


def test_generate_full_solution_selects_complete_cpp17_prompt(fake_llm):
    fake_llm.set([AIMessage(content="```cpp\nint main() { return 0; }\n```")])

    result = generate_node(
        {
            "question": "Show the complete solution.",
            "help_mode": "full_solution",
            "documents": [make_chunk("A relevant algorithm.")],
        }
    )

    prompt = as_text(fake_llm.calls[0]).lower()
    assert "complete, compilable c++17 program" in prompt
    assert "time and space complexity" in prompt
    assert result["answer"].startswith("```cpp")
    assert result["trace"] == ["generate: full_solution, 1 sources"]


def test_generate_debug_passes_student_code_and_reported_error(fake_llm):
    code = "int main() { return values[3]; }"
    fake_llm.set([AIMessage(content="The index is out of bounds. [1]\n```cpp\n...\n```")])

    generate_node(
        {
            "question": "This crashes with an out-of-range access.",
            "help_mode": "debug",
            "student_code": code,
            "documents": [make_chunk("Array accesses must stay within bounds.")],
        }
    )

    prompt = as_text(fake_llm.calls[0])
    assert "Student question:\nThis crashes with an out-of-range access." in prompt
    assert "Reported error:\nThis crashes with an out-of-range access." in prompt
    assert code in prompt


def test_generate_debug_without_code_answers_from_the_error(fake_llm):
    """Reached when the student answered the clarifying question with only the error message."""
    fake_llm.set([AIMessage(content="A segfault usually means... Please share your code. [1]")])

    result = generate_node(
        {
            "question": "My code crashes\n\nSegmentation fault (core dumped)",
            "help_mode": "debug",
            "documents": [make_chunk("Relevant context.")],
        }
    )

    prompt = as_text(fake_llm.calls[0])
    assert "The student did not paste any code" in prompt
    assert "Segmentation fault (core dumped)" in prompt
    assert result["trace"] == ["generate: debug, 1 sources"]


def test_generate_retry_includes_grade_review_and_compiler_feedback(fake_llm):
    fake_llm.set([AIMessage(content="A corrected answer. [1]")])

    generate_node(
        {
            "question": "Explain the solution.",
            "help_mode": "explain",
            "documents": [make_chunk("Relevant context.")],
            "retry_count": 1,
            "answer_grade": {"reason": "The answer omitted a boundary case."},
            "reviewer_feedback": "Clarify the loop invariant.",
            "code_check": {"errors": "error: expected ';'"},
        }
    )

    prompt = as_text(fake_llm.calls[0])
    assert "Your previous attempt was rejected because:" in prompt
    assert "The answer omitted a boundary case." in prompt
    assert "Clarify the loop invariant." in prompt
    assert "error: expected ';'" in prompt
    assert "Fix exactly that." in prompt


def test_generate_after_retrieval_retry_without_answer_feedback_is_first_generation(
    fake_llm,
):
    fake_llm.set([AIMessage(content="A grounded answer. [1]")])

    generate_node(
        {
            "question": "Explain the solution.",
            "help_mode": "explain",
            "documents": [make_chunk("Relevant context.")],
            "retry_count": 1,
        }
    )

    prompt = as_text(fake_llm.calls[0])
    assert "No previous answer rejection feedback." in prompt
    assert "Your previous attempt was rejected because:" not in prompt


@pytest.mark.parametrize(
    ("help_mode", "trace_mode"),
    [
        ("explain", "explain"),
        ("hint", "hint (level 0)"),
        ("full_solution", "full_solution"),
        ("debug", "debug"),
    ],
)
def test_generate_without_documents_returns_knowledge_base_message_without_model_call(
    fake_llm,
    help_mode,
    trace_mode,
):
    result = generate_node(
        {
            "question": "Can you help me?",
            "help_mode": help_mode,
            "documents": [],
        }
    )

    assert result["answer"] == "I couldn't find this in my C++ knowledge base."
    assert result["sources"] == []
    assert result["trace"] == [f"generate: {trace_mode}, 0 sources"]
    assert fake_llm.calls == []


def test_generate_prefixes_low_confidence_for_model_answers(fake_llm):
    fake_llm.set([AIMessage(content="A limited answer. [1]")])

    result = generate_node(
        {
            "question": "Explain the concept.",
            "help_mode": "explain",
            "documents": [make_chunk("Some supporting material.")],
            "low_confidence": True,
        }
    )

    assert result["answer"] == (
        "⚠️ Low confidence: limited supporting material.\n\nA limited answer. [1]"
    )


def test_generate_prefixes_low_confidence_on_empty_retrieval():
    result = generate_node(
        {
            "question": "Explain the concept.",
            "help_mode": "explain",
            "documents": [],
            "low_confidence": True,
        }
    )

    assert result["answer"] == (
        "⚠️ Low confidence: limited supporting material.\n\n"
        "I couldn't find this in my C++ knowledge base."
    )
