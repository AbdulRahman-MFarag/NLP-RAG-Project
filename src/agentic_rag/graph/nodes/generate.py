"""Generate grounded answers for retrieved tutoring questions."""

from langchain_core.documents import Document

from agentic_rag import llm
from agentic_rag.graph.prompts.generate import (
    DEBUG_PROMPT,
    EXPLAIN_PROMPT,
    FULL_SOLUTION_PROMPT,
    HINT_PROMPT,
)
from agentic_rag.graph.state import GraphState, SourceRef


NO_CODE_PLACEHOLDER = (
    "// The student did not paste any code. Explain the most likely causes of the reported\n"
    "// error, show what typically fixes each one, and ask the student to share the code."
)

_SOURCE_METADATA_FIELDS = (
    "chunk_id",
    "title",
    "heading",
    "section",
    "source_id",
    "doc_type",
    "display_text",
)


def _format_documents(documents: list[Document]) -> tuple[str, list[SourceRef]]:
    context_parts = []
    sources: list[SourceRef] = []
    for number, document in enumerate(documents, start=1):
        metadata = document.metadata
        missing_fields = [key for key in _SOURCE_METADATA_FIELDS if key not in metadata]
        if missing_fields:
            missing = ", ".join(missing_fields)
            raise ValueError(f"Retrieved document {number} is missing metadata: {missing}.")

        title = metadata["title"]
        section = metadata["section"]
        context_parts.append(
            f"[{number}] {title} › {section}\n{metadata['display_text']}"
        )
        sources.append(
            {
                "n": number,
                "chunk_id": metadata["chunk_id"],
                "title": title,
                "heading": metadata["heading"],
                "section": section,
                "source_id": metadata["source_id"],
                "doc_type": metadata["doc_type"],
                "page_start": metadata.get("page_start"),
            }
        )
    return "\n\n".join(context_parts), sources


def _retry_feedback(state: GraphState) -> str:
    answer_grade = state.get("answer_grade", {})
    code_check = state.get("code_check", {})
    feedback = [
        answer_grade.get("reason", "").strip(),
        state.get("reviewer_feedback", "").strip(),
        code_check.get("errors", "").strip(),
    ]
    reasons = list(dict.fromkeys(reason for reason in feedback if reason))
    if not reasons:
        return "No previous answer rejection feedback."
    return (
        "Your previous attempt was rejected because: "
        + "; ".join(reasons)
        + ". Fix exactly that."
    )


def _apply_low_confidence_prefix(answer: str, low_confidence: bool) -> str:
    if not low_confidence:
        return answer
    return f"⚠️ Low confidence: limited supporting material.\n\n{answer}"


def generate_node(state: GraphState) -> dict:
    help_mode = state.get("help_mode")
    prompt_templates = {
        "explain": EXPLAIN_PROMPT,
        "hint": HINT_PROMPT,
        "full_solution": FULL_SOLUTION_PROMPT,
        "debug": DEBUG_PROMPT,
    }
    if help_mode not in prompt_templates:
        raise ValueError(f"Unsupported help mode for generation: {help_mode!r}.")

    question = state["question"]
    documents = state.get("documents", [])
    trace_mode = (
        f"hint (level {state.get('hint_level', 0)})"
        if help_mode == "hint"
        else help_mode
    )
    if not documents:
        answer = _apply_low_confidence_prefix(
            "I couldn't find this in my C++ knowledge base.",
            state.get("low_confidence", False),
        )
        return {
            "answer": answer,
            "sources": [],
            "trace": [f"generate: {trace_mode}, 0 sources"],
        }

    context, sources = _format_documents(documents)
    prompt_values: dict[str, str | int] = {
        "current_problem": state.get("current_problem") or question,
        "question": question,
        "context": context,
        "retry_feedback": _retry_feedback(state),
    }
    if help_mode == "hint":
        hint_level = state.get("hint_level", 0)
        if type(hint_level) is not int or hint_level not in {0, 1, 2}:
            raise ValueError(f"Hint generation requires a level from 0 to 2, got {hint_level!r}.")
        prompt_values["hint_level"] = hint_level
    if help_mode == "debug":
        # The router asks for the code once (clarify) but never twice, so a student who replied
        # with only the error message reaches here without code: answer from the error instead.
        prompt_values["student_code"] = state.get("student_code") or NO_CODE_PLACEHOLDER
        prompt_values["error"] = question
    prompt = prompt_templates[help_mode].format(**prompt_values)
    response = llm.get_llm("generator").invoke(prompt)
    if not isinstance(response.content, str):
        raise TypeError("Generator model returned non-text content.")
    answer = response.content.strip()
    if not answer:
        raise ValueError("Generator model returned an empty response.")
    answer = _apply_low_confidence_prefix(answer, state.get("low_confidence", False))

    return {
        "answer": answer,
        "sources": sources,
        "trace": [f"generate: {trace_mode}, {len(sources)} sources"],
    }
