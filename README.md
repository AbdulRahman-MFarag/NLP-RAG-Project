# C++ DSA Teaching Assistant

> **A teaching assistant for data structures and algorithms in C++ that guides students with grounded explanations and step-by-step hints instead of giving away the answer.**

CppTutor uses retrieval-augmented generation and a routed LangGraph workflow to explain concepts, help debug C++, and guide learners through new problems. A solution is only shown after the learner requests it, and answers can pause for TA review.

## Evaluation results

The evaluation pipeline and report generator are implemented. The provider-backed agentic-versus-baseline runs, held-out labels, and human calibration required for final quality results have not yet been completed, so the headline metrics are intentionally reported as pending.

| Metric | Agentic tutor | Baseline |
|---|---:|---:|
| Held-out hint usefulness | Pending real evaluation | Pending real evaluation |
| Hint-leak rate | Pending real evaluation | Pending real evaluation |
| C++ compile rate | Pending real evaluation | Pending real evaluation |
| Answer faithfulness | Pending real evaluation | Pending real evaluation |

Fake-mode runs are for development and CI only; they are not quality evidence. See [the evaluation guide](docs/evaluation.md) and [the project results](docs/results/).

## Architecture

```mermaid
flowchart LR
    Student --> Web["Next.js tutor UI"]
    Web <-->|"SSE / JSON API"| API["FastAPI"]
    API --> Graph["LangGraph tutoring workflow"]
    Graph <-->|"retrieve / search"| FAISS["FAISS vector index"]
    Graph <-->|"chat / embeddings"| LLM["Configured LLM provider"]
    Graph <-->|"thread checkpoints"| SQLite["SQLite"]
    Graph --> Sources["Grounded answer with numbered citations"]
    Sources --> Web
```

The UI streams graph events and shows the current trace. The graph routes each turn, retrieves and grades evidence when needed, and pauses on clarification, solution approval, or TA review. SQLite preserves workflow state by thread; FAISS stores the indexed knowledge base.

See [the architecture guide](docs/architecture.md) for the full system and pipeline maps, and [the generated graph](docs/graph_generated.md) for the Mermaid output from the compiled LangGraph workflow.

## Tutoring modes and learner control

| Mode | What the tutor does |
|---|---|
| Explain | Teach a DSA concept using retrieved references and numbered citations. |
| Hint | Give progressive, solution-safe guidance; problem solution sections are excluded from hint retrieval. |
| Debug | Help diagnose submitted C++ code or an error message, then check generated code for syntax errors. |
| Solution | Retrieve and prepare a complete solution only after the learner confirms the solution gate. |

Three pauses keep the learner or TA in control: the tutor asks for clarification when a request is ambiguous, asks before revealing a full solution, and can wait for TA review before delivery. The review behavior is controlled by `REVIEW_ALL_ANSWERS`; full solutions and debug answers are reviewed even when that setting is disabled.

Two bounded retry loops help recover from weak answers: insufficient retrieved evidence triggers a rewritten search, while an answer that fails grading can be revised and checked again. Both use the shared retry budget.

## Example requests

| Path | Example | Expected behavior |
|---|---|---|
| General chat | “Hi, what can you help me learn?” | Explain the tutor's supported DSA and C++ help. |
| Out of scope | “What will the weather be in Cairo next year?” | Politely decline outside-scope requests without inventing an answer. |
| Clarification | “Can you explain this algorithm?” | Ask which algorithm, then continue on the same thread. |
| Explain | “Explain breadth-first search and when I should use it.” | Retrieve relevant material and answer with citations. |
| Hint | “Give me the first hint for finding a shortest path in an unweighted graph.” | Offer a progressive hint without exposing a stored solution. |
| Debug | “Why does this C++ loop skip the last element?” | Use the supplied code or error to explain the likely issue. |
| Solution gate | “Show me a complete C++ solution for a segment tree range-sum query.” | Ask the learner to confirm before retrieving and preparing a full solution. |
| TA review | Review the pending answer in the TA view. | Approve it or request a revision before it is delivered. |

## Quickstart

The backend requires Python 3.11 or 3.12. The live workflow also needs an API key, a downloaded knowledge base, and a built FAISS index. For a key-free UI walkthrough, use the scripted fake API mode instead.

### Run with Docker Compose

Install Docker Engine or Docker Desktop with the Compose plugin. The Compose setup builds separate API and web services; the web service waits for the API health check. The FAISS index and SQLite checkpoints stay in host directories, not in the container images.

See the [Docker decision record](docs/decisions/9.1-docker.md) for the container layout and operational details.

For a key-free walkthrough, no `.env` file or index is required:

```bash
FAKE_MODE=true docker compose up --build
```

In PowerShell, set the environment variable before starting Compose:

```powershell
$env:FAKE_MODE = "true"
docker compose up --build
```

Open `http://localhost:3000`; the API is available at `http://localhost:8000`. The fake runtime is for development and demos, not evaluation evidence.

For a real provider-backed run, create the root `.env` from `.env.example` and set `LLM_API_KEY`. Build the knowledge index with the one-off `index` profile, then start the app:

```bash
docker compose --profile index run --build --rm index
docker compose up --build
```

The index service downloads the declared sources and builds the FAISS index into `data/index/`. It requires a working provider key and access to the embedding model. When re-indexing an already running app, restart the API so it reloads the index:

```bash
docker compose restart api
```

Stop the services with `Ctrl+C` or `docker compose down`; the bind-mounted index, raw source files, embedding cache, and checkpoints remain on the host. On Linux, create `data/index`, `data/raw`, `data/cache`, and `data/checkpoints` with write access for UID 10001 before running Compose. The web image build needs internet access to fetch the Google font used by the app. For a non-local browser address, set `NEXT_PUBLIC_API_URL` before building because Next.js embeds it into the web bundle.

### Install the backend

From the repository root, create and activate a virtual environment, then install the project:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
```

On macOS or Linux, activate with `source .venv/bin/activate` and copy the environment file with `cp .env.example .env`.

### Run the web app with scripted fakes

Fake mode uses scripted model and retrieval responses; it needs neither an API key nor a vector index.

1. In the repository root `.env`, set `FAKE_MODE=true`, then start the API:

   ```powershell
   agentic-rag-api
   ```

2. In a second terminal:

   ```powershell
   cd web
   Copy-Item .env.example .env.local
   npm install
   npm run dev
   ```

   Open `http://localhost:3000`. On macOS or Linux, use `cp .env.example .env.local` instead of `Copy-Item`.

The frontend reads the backend address from `NEXT_PUBLIC_API_URL` in `web/.env.local` (default: `http://localhost:8000`). For real provider-backed use, set `FAKE_MODE=false`, configure `LLM_API_KEY` in the root `.env`, download the sources with `python scripts/download_data.py`, build the index with `agentic-rag-index`, then start the API and web app as above.

## Knowledge base and source licences

The tutor retrieves algorithm and C++ material from the sources declared in [`data/sources.json`](data/sources.json). The manifest is the source of truth for URLs and licence/access terms.

| Source | Content | Licence / access |
|---|---|---|
| [Competitive Programmer's Handbook](https://cses.fi/book/book.pdf) | Algorithms and data structures | Free PDF from the author; use permission confirmed by the project owner |
| [Open Data Structures (C++ edition)](https://opendatastructures.org/ods-cpp.pdf) | Data structures and implementations | CC BY 2.5 |
| [Alex's Anthology of Algorithms](https://github.com/alxli/algorithm-anthology) | Concise C++ algorithms | GPL-2.0 |
| [cp-algorithms](https://github.com/cp-algorithms/cp-algorithms) | Algorithm explanations and C++ examples | CC BY-SA 4.0 |
| [C++ Core Guidelines](https://github.com/isocpp/CppCoreGuidelines) | C++ programming guidance | Permissive licence; see the upstream repository |
| Project problem set | Team-authored practice problems | Written by the project team |

Respect the terms and notices of each upstream source. Downloaded documents and generated indexes are local data; do not commit them.

## Evaluation

The evaluation data lives in [`data/eval/`](data/eval/). Validate it and check that held-out material has not leaked into the index before running an evaluation:

```bash
python scripts/validate_eval_datasets.py data/eval/router.jsonl data/eval/qa.jsonl
python scripts/check_heldout_leakage.py
```

Provider-backed graph runs use the configured LLM and index by default. Each run prints a run ID and records are saved under `docs/results/runs/`:

```bash
agentic-rag-eval run --graph agentic --dataset data/eval/qa.jsonl
agentic-rag-eval run --graph baseline --dataset data/eval/qa.jsonl
agentic-rag-eval metrics <RUN_ID> --dataset data/eval/qa.jsonl
agentic-rag-eval judge <RUN_ID>
agentic-rag-eval report --agentic-run <AGENTIC_RUN_ID> --baseline-run <BASELINE_RUN_ID>
```

Use `--fake` on `run` or `judge` only for CI and pipeline tests; scripted results are not quality evidence. For human calibration, two reviewers must label the same 30 evaluated responses, including at least 10 hint responses, as described in [`data/eval/README.md`](data/eval/README.md). Held-out problem files, real provider-backed runs, and the human labels are still outstanding, so the results table above remains pending.

## Testing with fakes

Python tests never call a real model or the real index. Three fixtures from [`tests/conftest.py`](tests/conftest.py) replace them:

| Fixture | Replaces | Gives you |
|---|---|---|
| `fake_llm` | `llm.get_llm(role)` (every role) | a `FakeLLM`: script responses with `.set([...])`, read prompts in `.calls` |
| `fake_retriever` | `store.get_retriever(...)` | a `FakeRetriever`: set results with `.set([...])`, read searches in `.calls` |
| `fake_embeddings` | `llm.get_embeddings()` | deterministic vectors (same text → same vector) |

They work because nodes call `llm.get_llm(...)` and `store.get_retriever(...)` through the module ([contract section 3](docs/CONTRACT.md), node rule 3). If you write `from agentic_rag.llm import get_llm`, the fixture can't replace it and your test will try to reach the real API.

### Example: a node test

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

### What the fakes do

- **`FakeLLM`** returns scripted responses **in order**, one per call, and fails with a clear message when it runs out. That's how you script a loop: `fake_llm.set([fail, fail, pass])`.
  - `.with_structured_output(Schema)` returns the same fake, so script Pydantic objects directly.
  - `.batch([...])` uses one response per input.
  - It works inside `ChatPromptTemplate | llm` chains.
- **`FakeRetriever`** returns the same documents for every query. Each entry in `.calls` has the `query` plus the `k`, `exclude_sections`, `doc_types` and `search_type` the node asked for. Use it to check filters, e.g. that hint mode excludes `"solution"`.
- **`make_chunk(text, **overrides)`** builds a `Document` with every `ChunkMetadata` key ([contract section 6](docs/CONTRACT.md)). Override what matters: `make_chunk("...", section="solution", doc_type="problem")`.
- **`as_text(prompt)`** turns whatever a node sent (a string, a prompt value or a list of messages) into plain text for assertions.
- **`rewrite_replies(count=None)`** gives one scripted reply per query rewrite (4.3). A full-graph run whose search finds nothing relevant (an empty `fake_retriever`) rewrites until the retry budget is spent, so script `[router_result, *rewrite_replies()]`.

### Running tests

```bash
pytest -m "not live and not e2e"     # deterministic suite used in CI
pytest tests/test_fakes.py -q        # one focused file
pytest -m live                       # real API calls; needs LLM_API_KEY
ruff check .
```

Name a test file after what it tests (for example, `tests/test_router.py`). Pipeline integration tests use the `tests/test_pipeline<N>.py` naming pattern. The pytest fixtures above are different from the API's `FAKE_MODE`: fixtures isolate unit tests, while API fake mode starts a scripted end-to-end app without a model key or index.

## Repository layout

| Path | Purpose |
|---|---|
| `src/agentic_rag/` | Python API, LangGraph workflow, retrieval, ingestion, evaluation |
| `web/` | Next.js chat UI, trace panel, pause panels, and browser tests |
| `data/problems/` | Team-authored C++ practice problems |
| `data/eval/` | Routing and QA evaluation datasets; held-out data stays out of the index |
| `data/sources.json` | Knowledge-source manifest and licence metadata |
| `docs/` | Contracts, decisions, architecture, evaluation guidance, and results |
| `tests/` | Python unit and pipeline tests with deterministic fixtures |

Downloaded source files, generated indexes, environment secrets, and checkpoints are local runtime data; keep them out of commits.

## Team

Built by **Omar**, **Abdulrahman**, and **Ziad**.
