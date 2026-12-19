"""Answer grader node (stage 5.3)."""

from fakes import as_text, make_chunk

from agentic_rag.config import settings
from agentic_rag.graph.nodes.grade_answer import grade_answer_node
from agentic_rag.graph.schemas import AnswerGrade

FENCE = "`" * 3
DOCUMENTS = [
    make_chunk("Binary search halves the range: O(log n).", title="CPH", section="body"),
    make_chunk("Use lower_bound for the first position.", title="cp-algorithms", section="body"),
]
NO_CODE = {"ran": False, "ok": None, "errors": "", "blocks": 0}


def verdict(grounded=True, answers_question=True, leak=None, score=0.9, reason="") -> AnswerGrade:
    return AnswerGrade(grounded=grounded, answers_question=answers_question, leak=leak,
                       score=score, reason=reason)


def grade(fake_llm, result: AnswerGrade | None = None, **state) -> dict:
    fake_llm.set([result or verdict()])
    full_state = {"question": "How fast is binary search?", "help_mode": "explain",
                  "answer": "It runs in O(log n) [1].", "documents": DOCUMENTS,
                  "code_check": NO_CODE, "retry_count": 0, **state}
    return grade_answer_node(full_state)


def cpp_block(lines: int) -> str:
    body = "\n".join(f"    step({n});" for n in range(lines))
    return f"{FENCE}cpp\n{body}\n{FENCE}"


# ---------------------------------------------------------------- grounded and answers the question

def test_a_grounded_answer_passes(fake_llm):
    result = grade(fake_llm)

    assert result["answer_grade"]["passed"] is True
    assert result["trace"] == ["grade_answer: 0.90 grounded leak=n/a compiles=skipped"]
    assert "low_confidence" not in result


def test_prompt_numbers_the_documents_like_the_generator(fake_llm):
    grade(fake_llm)

    prompt = as_text(fake_llm.calls[0])
    assert "[1] CPH › body\nBinary search halves the range" in prompt
    assert "[2] cp-algorithms › body\nUse lower_bound" in prompt
    assert "Answer to grade:\nIt runs in O(log n) [1]." in prompt
    assert "leak: set it to false" in prompt


def test_an_ungrounded_answer_fails_with_the_model_reason(fake_llm):
    result = grade(fake_llm, verdict(grounded=False, score=0.3, reason="claims O(1) but [1] says O(log n)"))

    grade_dict = result["answer_grade"]
    assert grade_dict["passed"] is False
    assert grade_dict["reason"] == "claims O(1) but [1] says O(log n)"
    assert result["trace"] == ["grade_answer: 0.30 ungrounded leak=n/a compiles=skipped (failed)"]


def test_an_answer_that_misses_the_question_fails(fake_llm):
    result = grade(fake_llm, verdict(answers_question=False, reason="explains sorting instead"))

    assert result["answer_grade"]["passed"] is False


def test_no_documents_fails_without_calling_the_model(fake_llm):
    result = grade_answer_node({"question": "q", "help_mode": "explain", "answer": "I couldn't find this.",
                                "documents": [], "code_check": NO_CODE, "retry_count": 0})

    assert fake_llm.calls == []
    assert result["answer_grade"]["passed"] is False
    assert result["answer_grade"]["reason"] == "No supporting documents were found."


# ---------------------------------------------------------------- hint leak

def test_hint_prompt_asks_the_leak_question(fake_llm):
    grade(fake_llm, verdict(leak=False), help_mode="hint", answer="Think about halving the range.")

    assert "this answer is a HINT" in as_text(fake_llm.calls[0])


def test_a_long_code_block_in_a_hint_is_a_leak_even_if_the_model_says_no(fake_llm):
    result = grade(fake_llm, verdict(leak=False), help_mode="hint", answer=f"Try this:\n{cpp_block(6)}")

    grade_dict = result["answer_grade"]
    assert grade_dict["leak"] is True
    assert grade_dict["passed"] is False
    assert "the hint contains a 6-line C++ code block" in grade_dict["reason"]


def test_a_short_code_snippet_in_a_hint_is_left_to_the_model(fake_llm):
    result = grade(fake_llm, verdict(leak=False), help_mode="hint", answer=f"Like:\n{cpp_block(5)}")

    assert result["answer_grade"]["leak"] is False
    assert result["answer_grade"]["passed"] is True


def test_the_model_can_flag_a_leak_without_code(fake_llm):
    result = grade(fake_llm, verdict(leak=True, reason="lists every step of the solution"),
                   help_mode="hint", answer="Step 1... Step 9 gives the answer.")

    grade_dict = result["answer_grade"]
    assert grade_dict["passed"] is False
    assert grade_dict["reason"] == "the hint gives the solution away: lists every step of the solution"


def test_leak_is_ignored_outside_hint_mode(fake_llm):
    result = grade(fake_llm, verdict(leak=True), help_mode="full_solution", answer=cpp_block(30))

    assert result["answer_grade"]["leak"] is None
    assert result["answer_grade"]["passed"] is True


# ---------------------------------------------------------------- compiles

def test_compile_errors_fail_the_answer_and_are_quoted(fake_llm):
    errors = "main.cpp:3:5: error: expected ';' before 'return'" + "x" * 400
    code_check = {"ran": True, "ok": False, "errors": errors, "blocks": 1}

    result = grade(fake_llm, help_mode="full_solution", code_check=code_check)

    grade_dict = result["answer_grade"]
    assert grade_dict["passed"] is False
    assert grade_dict["compiles"] is False
    assert grade_dict["reason"] == f"compile errors: {errors[:300]}"
    assert result["trace"][0].endswith("compiles=no (failed)")


def test_compiling_code_is_recorded(fake_llm):
    result = grade(fake_llm, help_mode="full_solution", code_check={"ran": True, "ok": True, "errors": "", "blocks": 1})

    assert result["answer_grade"]["compiles"] is True
    assert result["answer_grade"]["passed"] is True


# ---------------------------------------------------------------- low confidence

def test_failing_with_retries_left_does_not_set_low_confidence(fake_llm):
    result = grade(fake_llm, verdict(grounded=False), retry_count=settings.max_retries - 1)

    assert "low_confidence" not in result


def test_failing_with_no_retries_left_sets_low_confidence(fake_llm):
    result = grade(fake_llm, verdict(grounded=False), retry_count=settings.max_retries)

    assert result["low_confidence"] is True
