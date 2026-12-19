"""Deterministic graph dependencies for API demos and tests."""

import re
from typing import Any

from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from agentic_rag.graph.schemas import AnswerGrade, DocGrade, JudgeResult, RouterResult
from agentic_rag.graph.state import LLMRole

_DEMO_DOCUMENTS = [
    Document(
        page_content="A hash table maps keys to buckets using a hash function.",
        metadata={
            "chunk_id": "demo:hash-tables",
            "title": "DSA Demo Notes",
            "heading": "Hash tables",
            "source_id": "demo",
            "doc_type": "explanation",
            "section": "body",
            "display_text": "A hash table maps keys to buckets using a hash function.",
            "doc_id": "demo",
            "chunk_index": 0,
            "url": "",
            "licence": "demo",
            "n_tokens": 11,
        },
    ),
    Document(
        page_content=(
            "RAII ties resource lifetime to object lifetime: constructors acquire resources, "
            "and destructors release them."
        ),
        metadata={
            "chunk_id": "demo:raii",
            "title": "C++ Demo Notes",
            "heading": "Resource acquisition is initialization",
            "source_id": "demo",
            "doc_type": "explanation",
            "section": "body",
            "display_text": (
                "RAII ties resource lifetime to object lifetime: constructors acquire resources, "
                "and destructors release them."
            ),
            "doc_id": "demo",
            "chunk_index": 1,
            "url": "",
            "licence": "demo",
            "n_tokens": 18,
        },
    ),
]


def _prompt_text(prompt: Any) -> str:
    if isinstance(prompt, str):
        return prompt
    if hasattr(prompt, "to_string"):
        return prompt.to_string()
    return str(prompt)


def _student_question(prompt: str) -> str:
    marker = "## Student message\n"
    if marker not in prompt:
        return prompt
    message = prompt.rsplit(marker, 1)[1]
    return message.split("\n", 1)[1] if "\n" in message else message


def _router_result(prompt: str) -> RouterResult:
    question = _student_question(prompt)
    lowered = question.lower()
    context = prompt.split("## Student message", 1)[0]
    current_problem = ""
    for line in context.splitlines():
        if line.startswith("Current problem:"):
            current_problem = line.split(":", 1)[1].strip()
            break
    is_follow_up = bool(current_problem and current_problem != "(none)" and "another hint" in lowered)
    if re.search(r"\b(hi|hello|hey|thanks|thank you)\b", lowered):
        route, help_mode = "chat", "explain"
    elif "my code doesn't work" in lowered or "help me with my assignment" in lowered:
        route, help_mode = "clarify", "debug"
    elif any(term in lowered for term in ("full solution", "complete solution", "full code")):
        route, help_mode = "retrieve", "full_solution"
    elif "hint" in lowered:
        route, help_mode = "retrieve", "hint"
    else:
        route, help_mode = "retrieve", "explain"
    return RouterResult(
        route=route,
        help_mode=help_mode,
        complexity="simple",
        is_follow_up=is_follow_up,
        confidence=0.99,
        reason="Scripted deterministic demo response.",
    )


class ScriptedFakeLLM:
    """A fixed-output stand-in implementing the graph's small LLM interface."""

    def __init__(self, role: LLMRole):
        self.role = role

    def with_structured_output(self, schema: type) -> "ScriptedStructuredLLM":
        return ScriptedStructuredLLM(self.role, schema)

    def invoke(self, prompt: Any, **kwargs: Any) -> AIMessage:
        text = _prompt_text(prompt)
        if self.role == "generator" and "Student's message:" in text:
            answer = "Hello! I can explain DSA concepts, give hints, debug C++, and provide solutions."
        elif self.role == "generator" and "clarifying" in text.lower():
            answer = "What specific problem and expected behavior are you working with?"
        elif self.role == "generator" and "raii" in text.lower():
            answer = (
                "RAII ties resource lifetime to object lifetime: constructors acquire resources "
                "and destructors release them automatically. [1]"
            )
        else:
            answer = (
                "A hash table uses a hash function to map keys to buckets. "
                "Collisions can be handled by chaining or open addressing. [1]"
            )
        return AIMessage(content=answer)

    def batch(self, prompts: list[Any], **kwargs: Any) -> list[AIMessage]:
        return [self.invoke(prompt) for prompt in prompts]


class ScriptedStructuredLLM:
    def __init__(self, role: LLMRole, schema: type):
        self.role = role
        self.schema = schema

    def invoke(self, prompt: Any, **kwargs: Any) -> Any:
        if self.schema is RouterResult:
            return _router_result(_prompt_text(prompt))
        if self.schema is DocGrade:
            return DocGrade(relevant=True, score=1.0, reason="Relevant demo passage.")
        if self.schema is AnswerGrade:
            return AnswerGrade(
                grounded=True,
                answers_question=True,
                leak=False,
                score=1.0,
                reason="Grounded scripted demo answer.",
            )
        if self.schema is JudgeResult:
            return JudgeResult(
                faithful=True,
                relevant=True,
                correct=True,
                hint_useful=True,
                hint_leaks=False,
                reason="Scripted demo judgment.",
            )
        raise ValueError(f"Unsupported fake structured output schema: {self.schema.__name__}")

    def batch(self, prompts: list[Any], **kwargs: Any) -> list[Any]:
        return [self.invoke(prompt) for prompt in prompts]


class ScriptedFakeRuntime:
    """Supplies fixed models and one fixed retrieval result for FAKE_MODE."""

    def get_llm(self, role: LLMRole) -> ScriptedFakeLLM:
        return ScriptedFakeLLM(role)

    def get_retriever(self, **kwargs: Any) -> "ScriptedFakeRetriever":
        return ScriptedFakeRetriever()


class ScriptedFakeRetriever:
    def invoke(self, query: str, **kwargs: Any) -> list[Document]:
        document = _DEMO_DOCUMENTS[1] if "raii" in query.lower() else _DEMO_DOCUMENTS[0]
        return [document]
