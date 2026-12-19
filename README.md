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

Docker Compose instructions are pending stage 9.1; this repository does not yet contain a Dockerfile or Compose configuration.
