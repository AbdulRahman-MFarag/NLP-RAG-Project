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
