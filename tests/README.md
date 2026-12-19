# Testing with the fakes

Node tests never call a real model or the real index. Three fixtures from `conftest.py` replace them:

| Fixture | Replaces | Gives you |
|---|---|---|
| `fake_llm` | `llm.get_llm(role)` (every role) | a `FakeLLM`: script responses with `.set([...])`, read prompts in `.calls` |
| `fake_retriever` | `store.get_retriever(...)` | a `FakeRetriever`: set results with `.set([...])`, read searches in `.calls` |
| `fake_embeddings` | `llm.get_embeddings()` | deterministic vectors (same text → same vector) |

They work because nodes call `llm.get_llm(...)` and `store.get_retriever(...)` through the module (CONTRACT.md §3, node rule 3). If you write `from agentic_rag.llm import get_llm`, the fixture can't replace it and your test will try to reach the real API.

## Example: a node test

```python
from fakes import as_text, make_chunk

from agentic_rag.graph.nodes.grade_docs import grade_docs_node
from agentic_rag.graph.schemas import DocGrade


def test_keeps_only_relevant_documents(fake_llm):
    fake_llm.set([
        DocGrade(relevant=True, score=0.9, reason="Same algorithm."),
        DocGrade(relevant=False, score=0.1, reason="Different topic."),
    ])
    state = {
        "question": "How does BFS work?",
        "help_mode": "explain",
        "retry_count": 0,
        "documents": [make_chunk("BFS uses a queue."), make_chunk("Heaps keep the minimum on top.")],
    }

    update = grade_docs_node(state)

    assert [d.page_content for d in update["documents"]] == ["BFS uses a queue."]
    assert "How does BFS work?" in as_text(fake_llm.calls[0])
```

## What the fakes do

- **`FakeLLM`** returns the scripted responses **in order**, one per call, and fails with a clear message when it runs out. That's how you script a loop: `fake_llm.set([fail, fail, pass])`.
  - `.with_structured_output(Schema)` returns the same fake, so script Pydantic objects directly.
  - `.batch([...])` uses one response per input.
  - It works inside `ChatPromptTemplate | llm` chains.
- **`FakeRetriever`** returns the same documents for every query. Each entry in `.calls` has the `query` plus the `k`, `exclude_sections`, `doc_types` and `search_type` the node asked for. Use it to check filters, e.g. that hint mode excludes `"solution"`.
- **`make_chunk(text, **overrides)`** builds a `Document` with every `ChunkMetadata` key (CONTRACT.md §6). Override what matters: `make_chunk("...", section="solution", doc_type="problem")`.
- **`as_text(prompt)`** turns whatever a node sent (a string, a prompt value or a list of messages) into plain text for assertions.
- **`rewrite_replies(count=None)`** gives one scripted reply per query rewrite (4.3). A full-graph run whose search finds nothing relevant (an empty `fake_retriever`) rewrites until the retry budget is spent, so script `[router_result, *rewrite_replies()]`.

## Running tests

```bash
pytest -m "not live and not e2e"     # what CI runs
pytest tests/test_fakes.py -q        # one file
pytest -m live                       # real API calls, needs LLM_API_KEY; run by hand only
```

Name your file after what it tests (`tests/test_router.py`). Pipeline integration tests are `tests/test_pipeline<N>.py`, written by the last stage of each pipeline.
