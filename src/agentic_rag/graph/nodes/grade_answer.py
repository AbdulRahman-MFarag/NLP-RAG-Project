"""Answer grader (stage 5.3): grounded, answers the question, no hint leak, and the code compiles.

Decision record: docs/decisions/5.3-answer-grader.md.
"""

from langchain_core.documents import Document

from agentic_rag import llm
from agentic_rag.config import settings
from agentic_rag.graph.prompts.grade_answer import GRADE_ANSWER_PROMPT, HINT_LEAK_PROMPT, NO_LEAK_CHECK
from agentic_rag.graph.schemas import AnswerGrade
from agentic_rag.graph.state import AnswerGradeDict, GraphState
from agentic_rag.tools.cpp_check import extract_cpp_blocks

# A hint containing a C++ block longer than this is a leak, whatever the model says (CONTRACT.md §4).
MAX_HINT_CODE_LINES = 5
MAX_COMPILE_ERROR_CHARACTERS = 300


def number_documents(documents: list[Document]) -> str:
    """The documents numbered exactly as the generator showed them, so [n] citations line up."""
    parts = []
    for number, document in enumerate(documents, start=1):
        metadata = document.metadata
        text = metadata.get("display_text") or document.page_content
        parts.append(f"[{number}] {metadata.get('title', '')} › {metadata.get('section', '')}\n{text}")
    return "\n\n".join(parts)


def longest_cpp_block(answer: str) -> int:
    """Line count of the longest C++ code block in the answer (0 if there is none)."""
    return max((len(block.strip("\n").splitlines()) for block in extract_cpp_blocks(answer)), default=0)


def compile_result(code_check: dict) -> bool | None:
    """True or False when the compiler ran, None when there was no code or no compiler."""
    return code_check.get("ok") if code_check.get("ran") else None


def grade_answer_node(state: GraphState) -> dict:
    """Merge the three checks into answer_grade; low_confidence when it fails with no retries left."""
    help_mode = state.get("help_mode")
    answer = state.get("answer", "")
    documents = state.get("documents", [])
    compiles = compile_result(state.get("code_check") or {})

    if documents:
        leak_check = HINT_LEAK_PROMPT if help_mode == "hint" else NO_LEAK_CHECK
        prompt = GRADE_ANSWER_PROMPT.format(
            question=state["question"],
            help_mode=help_mode,
            documents=number_documents(documents),
            answer=answer,
            leak_check=leak_check,
        )
        verdict: AnswerGrade = llm.get_llm("grader").with_structured_output(AnswerGrade).invoke(prompt)
    else:
        # Only reached once the retries are spent (route_after_docs); nothing to ground the answer in.
        verdict = AnswerGrade(grounded=False, answers_question=False, leak=None, score=0.0,
                              reason="No supporting documents were found.")

    reasons = [verdict.reason.strip()] if not (verdict.grounded and verdict.answers_question) else []
    leak = verdict.leak if help_mode == "hint" else None
    if help_mode == "hint":
        code_lines = longest_cpp_block(answer)
        if code_lines > MAX_HINT_CODE_LINES:
            leak = True  # the rule overrides the model
            reasons.append(f"the hint contains a {code_lines}-line C++ code block")
        elif leak:
            reasons.append(f"the hint gives the solution away: {verdict.reason.strip()}")
    if compiles is False:
        errors = (state.get("code_check") or {}).get("errors", "")
        reasons.append(f"compile errors: {errors[:MAX_COMPILE_ERROR_CHARACTERS]}")

    passed = verdict.grounded and verdict.answers_question and not leak and compiles is not False
    answer_grade: AnswerGradeDict = {
        "passed": passed,
        "score": verdict.score,
        "grounded": verdict.grounded,
        "answers_question": verdict.answers_question,
        "leak": leak,
        "compiles": compiles,
        "reason": "; ".join(reason for reason in reasons if reason),
    }
    update: dict = {"answer_grade": answer_grade, "trace": [trace_line(answer_grade)]}
    if not passed and state.get("retry_count", 0) >= settings.max_retries:
        update["low_confidence"] = True
    return update


def trace_line(grade: AnswerGradeDict) -> str:
    """e.g. "grade_answer: 0.82 grounded leak=no compiles=yes"."""
    grounded = "grounded" if grade["grounded"] else "ungrounded"
    leak = {True: "yes", False: "no", None: "n/a"}[grade["leak"]]
    compiles = {True: "yes", False: "no", None: "skipped"}[grade["compiles"]]
    verdict = "" if grade["passed"] else " (failed)"
    return f"grade_answer: {grade['score']:.2f} {grounded} leak={leak} compiles={compiles}{verdict}"
