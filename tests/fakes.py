"""Deterministic stand-ins for the LLM and the retriever. Usage: tests/README.md."""
from typing import Any, Literal

from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.prompt_values import PromptValue

from agentic_rag.config import settings
from agentic_rag.graph.state import DocType, Section


class FakeLLM:
    """Returns scripted responses in order and records every prompt it receives.

    One instance plays every role (router, grader, generator, judge).
    `with_structured_output` returns the same instance, so tests script Pydantic
    objects such as `RouterResult(...)` directly as responses.
    """

    def __init__(self, responses: list[Any] | None = None):
        self.responses = list(responses or [])
        self.calls: list[Any] = []

    def set(self, responses: list[Any]) -> None:
        """Replace the remaining scripted responses."""
        self.responses = list(responses)

    def invoke(self, prompt: Any, config: Any = None, **kwargs: Any) -> Any:
        self.calls.append(prompt)
        if not self.responses:
            raise AssertionError(
                f"FakeLLM ran out of scripted responses on call {len(self.calls)}. "
                "Add more with fake_llm.set([...])."
            )
        return self.responses.pop(0)

    def batch(self, prompts: list[Any], config: Any = None, **kwargs: Any) -> list[Any]:
        return [self.invoke(prompt) for prompt in prompts]

    def with_structured_output(self, schema: Any, **kwargs: Any) -> "FakeLLM":
        return self

    def __call__(self, prompt: Any) -> Any:
        """Lets LangChain wrap the fake inside `prompt | llm` chains."""
        return self.invoke(prompt)


class FakeRetriever:
    """Returns the same documents for every query and records each search.

    `search` has the exact signature of `store.get_retriever` (CONTRACT.md §7),
    so a call with a wrong argument fails the same way it would in production.
    """

    def __init__(self, documents: list[Document] | None = None):
        self.documents = list(documents or [])
        self.calls: list[dict[str, Any]] = []
        self._search_settings: dict[str, Any] = {}

    def set(self, documents: list[Document]) -> None:
        self.documents = list(documents)

    def search(
        self,
        k: int | None = None,
        exclude_sections: list[Section] | None = None,
        doc_types: list[DocType] | None = None,
        search_type: Literal["similarity", "mmr"] | None = None,
    ) -> "FakeRetriever":
        """Stands in for `store.get_retriever(...)`; the settings apply to the next queries."""
        self._search_settings = {
            "k": k,
            "exclude_sections": exclude_sections,
            "doc_types": doc_types,
            "search_type": search_type,
        }
        return self

    def invoke(self, query: str, config: Any = None, **kwargs: Any) -> list[Document]:
        self.calls.append({"query": query, **self._search_settings})
        return list(self.documents)


def make_chunk(text: str, **metadata: Any) -> Document:
    """Build a Document carrying every ChunkMetadata key (CONTRACT.md §6).

    Override any field by keyword, e.g. `make_chunk("...", section="solution")`.
    """
    doc_id = metadata.get("doc_id", "test-doc")
    chunk_index = metadata.get("chunk_index", 0)
    defaults = {
        "doc_id": doc_id,
        "source_id": "test-source",
        "title": "Test Book",
        "doc_type": "book",
        "url": "",
        "licence": "test",
        "chunk_id": f"{doc_id}:{chunk_index}",
        "chunk_index": chunk_index,
        "section": "body",
        "heading": "",
        "n_tokens": len(text.split()),
        "display_text": text,
    }
    return Document(page_content=text, metadata={**defaults, **metadata})


def rewrite_replies(count: int | None = None) -> list[AIMessage]:
    """Scripted replies for the rewrite node (4.3), one per rewrite.

    A full-graph run whose search finds nothing relevant rewrites the query until the shared retry
    budget is spent, so it needs settings.max_retries of these after the router's response.
    """
    if count is None:
        count = settings.max_retries
    return [AIMessage(content=f"rewritten query {n}") for n in range(1, count + 1)]


def as_text(prompt: Any) -> str:
    """The text of a recorded prompt, whatever form the node sent it in.

    Handles plain strings, prompt values from `ChatPromptTemplate`, and lists
    of chat messages, so tests can assert with `"feedback" in as_text(call)`.
    """
    if isinstance(prompt, str):
        return prompt
    if isinstance(prompt, PromptValue):
        return prompt.to_string()
    if isinstance(prompt, list):
        return "\n".join(as_text(getattr(item, "content", item)) for item in prompt)
    return str(prompt)
