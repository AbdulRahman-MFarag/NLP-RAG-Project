# Architecture

## System overview

```mermaid
flowchart LR
    Student --> Web["Next.js tutor UI"]
    Web <-->|"SSE / JSON API"| API["FastAPI"]
    API --> Graph["LangGraph tutoring workflow"]
    Graph <-->|"retrieve / search"| FAISS["FAISS vector index"]
    Graph <-->|"chat / embeddings"| LLM["Configured LLM provider"]
    Graph <-->|"thread checkpoints"| SQLite["SQLite checkpoint store"]
    Manifest["data/sources.json"] --> Ingest["Download, parse, clean, and chunk"]
    Ingest -->|"embed and index"| FAISS
    Graph -->|"answer, citations, trace, and pause events"| API
    API --> Web
```

The Next.js client sends questions and pause responses to FastAPI. The API streams LangGraph events over server-sent events (SSE); the client renders the answer, citations, trace, and any pending clarification, solution-gate, or review panel. A conversation thread ID ties requests to persisted graph state.

The ingestion pipeline reads the source manifest, downloads or copies allowed sources, parses and chunks them, embeds the chunks, then writes a local FAISS index. At runtime, the graph retrieves from this index and calls the configured chat model. SQLite stores graph checkpoints so a paused thread can resume. API fake mode swaps the provider and retriever for scripted dependencies and uses in-memory checkpoints.

## Tutoring workflow

The router chooses a chat/refusal, clarification, solution-gate, or knowledge path. Knowledge requests retrieve documents, grade their relevance, and rewrite the query when evidence is insufficient. The answer path generates from retrieved context, checks C++ syntax when applicable, grades the answer, and retries within the shared budget when needed. The workflow can pause for TA review before delivery.

The repository's pipeline dependencies are:

```mermaid
flowchart LR
    P1["1 Foundation"] --> P2["2 Knowledge base"]
    P1 --> P3["3 Routing"]
    P2 --> P4["4 Retrieval loop"]
    P3 --> P4
    P4 --> P5["5 Answer loop"]
    P3 --> P6["6 HITL and memory"]
    P5 --> P6
    P6 --> P7["7 Serving and web app"]
    P6 --> P8["8 Evaluation"]
    P2 --> P8
    P7 --> P9["9 Ship"]
    P8 --> P9
```

This dependency map is also maintained in the [project plan](PROJECT_PLAN.md). For the exact compiled node graph, see [the generated graph output](graph_generated.md).

## Architecture decision records

- [Per-turn versus persistent state](adr/0001-per-turn-vs-persistent-state.md)
- [FAISS metadata post-filtering](adr/0002-faiss-metadata-post-filtering.md)
- [PDF monospace code detection](adr/0002-pdf-monospace-code-detection.md)
- [Syntax-only C++ verification](adr/0003-syntax-only-cpp-verifier.md)
- [Clarification interrupt and resume](adr/0004-clarification-interrupt-resume.md)
- [Template-based refusal](adr/0005-template-refusal.md)
- [Human-review pause panels](adr/0006-pause-panels.md)
- [Evaluation harness](adr/0007-evaluation-harness.md)
