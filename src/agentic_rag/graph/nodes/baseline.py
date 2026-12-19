"""Baseline RAG nodes for Pipeline 2 smoke testing."""

from agentic_rag import llm
from agentic_rag.retrieval import store


BASELINE_PROMPT = (
    "Answer using the context below. If the context is insufficient, say so.\n\n"
    "Question: {question}\n\nContext:\n{context}"
)


def baseline_retrieve_node(state: dict) -> dict:
    documents = store.get_retriever().invoke(state["question"])
    return {
        "documents": documents,
        "trace": [f"retrieve: {len(documents)} baseline docs"],
    }


def baseline_generate_node(state: dict) -> dict:
    context = "\n\n".join(document.page_content for document in state.get("documents", []))
    prompt = BASELINE_PROMPT.format(
        question=state["question"],
        context=context or "(no retrieved context)",
    )
    answer = llm.get_llm("generator").invoke(prompt).content
    return {"answer": answer, "trace": ["baseline_generate: plain context answer"]}
