# Shared Contract v1.3

> **The single source of truth** for every name, type and message that crosses from one person's code into another's. If this file and `PROJECT_PLAN.md` disagree, **this file wins**.
>
> **Who puts it into code:** Abdulrahman copies the Python parts into the files listed below in stage **1.2** (his commits). Omar copies the TypeScript part into `web/lib/types.ts` in stage **7.2**. Ziad copies the API models into `api/models.py` in stage **7.1**. **Don't edit the code versions without changing this file in the same PR** (see section 13).

| Section | What | Lives in (code) |
|---|---|---|
| 1 | Fixed vocabularies (routes, help modes, …) | `src/agentic_rag/graph/state.py` |
| 2 | Node names and edges | `src/agentic_rag/graph/names.py`, `edges.py` |
| 3 | Graph state | `src/agentic_rag/graph/state.py` |
| 4 | LLM output schemas | `src/agentic_rag/graph/schemas.py` |
| 5 | Pause and resume messages | `src/agentic_rag/graph/payloads.py` |
| 6 | Chunk metadata (knowledge base) | `src/agentic_rag/ingestion/metadata.py` |
| 7 | Function signatures (hand-offs between stages) | the files named in each row |
| 8 | Trace line format | every node |
| 9 | Settings | `src/agentic_rag/config.py`, `.env.example` |
| 10 | HTTP API and SSE events | `src/agentic_rag/api/models.py` |
| 11 | TypeScript mirror | `web/lib/types.ts` |
| 12 | Data file formats (problems, eval sets, run records) | `data/`, `src/agentic_rag/evaluation/records.py` |
| 13 | How to change this contract | – |

---

## 1. Fixed vocabularies

Exact strings: lowercase, with underscores. Never use other spellings.

```python
# src/agentic_rag/graph/state.py  (top of file)
from typing import Literal

Route = Literal["chat", "clarify", "retrieve", "out_of_scope"]
HelpMode = Literal["explain", "hint", "full_solution", "debug"]
Complexity = Literal["simple", "complex"]
DocType = Literal["book", "explanation", "guideline", "problem"]
Section = Literal["statement", "hint_1", "hint_2", "hint_3", "solution", "explanation", "body"]
Difficulty = Literal["easy", "medium", "hard"]
PauseKind = Literal["clarification", "solution_gate", "review"]
ReviewAction = Literal["approve", "edit", "revise"]
GateChoice = Literal["hint", "full"]
LLMRole = Literal["router", "grader", "generator", "judge"]
EvalSplit = Literal["in_corpus", "held_out"]
```

**What the values mean:**

| Value | Meaning |
|---|---|
| `route="chat"` | greeting / "what can you do" |
| `route="out_of_scope"` | not programming; C++ outside DSA and the language basics it needs; writing or debugging code in another language |
| `route="clarify"` | missing the problem, the code or the error, or the router isn't confident |
| `route="retrieve"` | any DSA or needed C++ question (including a DSA *concept* question that mentions another language; the answer is given in C++) |
| `help_mode="explain"` | explain a concept |
| `help_mode="hint"` | next hint on the ladder, **no code** |
| `help_mode="full_solution"` | complete compilable C++17 program |
| `help_mode="debug"` | find and fix the bug in `student_code` |
| `section` | **fixed set only.** Problem chunks use the problem headings; every other chunk is `"body"`. The heading text of book and article chunks goes in `heading` (section 6), **not** in `section`. |

---

## 2. Node names and edges

Edge functions return **node names directly**, so `builder.py` needs no mapping dictionaries.

```python
# src/agentic_rag/graph/names.py
ROUTER = "router"
CHAT = "chat"
MAKE_CLARIFYING_QUESTION = "make_clarifying_question"
ASK_USER = "ask_user"
SOLUTION_GATE = "solution_gate"
RETRIEVE = "retrieve"
GRADE_DOCS = "grade_docs"
REWRITE = "rewrite"
GENERATE = "generate"
CHECK_CODE = "check_code"
GRADE_ANSWER = "grade_answer"
REVIEW = "review"
DELIVER = "deliver"
BASELINE_GENERATE = "baseline_generate"   # baseline graph only

ALL_NODES = [ROUTER, CHAT, MAKE_CLARIFYING_QUESTION, ASK_USER, SOLUTION_GATE, RETRIEVE,
             GRADE_DOCS, REWRITE, GENERATE, CHECK_CODE, GRADE_ANSWER, REVIEW, DELIVER]
```

**Every edge in `build_graph()`:**

| From | Kind | To | Function (in `edges.py`) | Owner |
|---|---|---|---|---|
| `START` | fixed | `router` | – | 1.2 |
| `router` | conditional | `chat` · `make_clarifying_question` · `solution_gate` · `retrieve` | `route_after_router(state) -> str` | 3.1 Omar |
| `chat` | fixed | `END` | – | 1.2 |
| `make_clarifying_question` | fixed | `ask_user` | – | 1.2 |
| `ask_user` | fixed | `router` | – | 1.2 |
| `solution_gate` | fixed | `retrieve` | – | 1.2 |
| `retrieve` | fixed | `grade_docs` | – | 1.2 |
| `grade_docs` | conditional | `generate` · `rewrite` | `route_after_docs(state) -> str` | 4.3 Omar |
| `rewrite` | fixed | `retrieve` | – | 1.2 |
| `generate` | fixed | `check_code` | – | 1.2 |
| `check_code` | fixed | `grade_answer` | – | 1.2 |
| `grade_answer` | conditional | `rewrite` · `review` · `deliver` | `route_after_answer(state) -> str` | 5.3 Omar |
| `review` | conditional | `deliver` · `rewrite` | `route_after_review(state) -> str` | 6.2 Abdulrahman |
| `deliver` | fixed | `END` | – | 1.2 |

**The exact rules each edge function implements:**

```python
def route_after_router(state) -> str:
    if state["route"] in ("chat", "out_of_scope"):          return CHAT
    if state["route"] == "clarify":                          return MAKE_CLARIFYING_QUESTION
    if state["help_mode"] == "full_solution" and state.get("hint_level", 0) == 0:
                                                             return SOLUTION_GATE
    return RETRIEVE

def route_after_docs(state) -> str:
    if state["doc_grade"]["passed"]:                         return GENERATE
    if state["retry_count"] < settings.max_retries:          return REWRITE
    return GENERATE                                          # grade_docs already set low_confidence

def route_after_answer(state) -> str:
    if not state["answer_grade"]["passed"] and state["retry_count"] < settings.max_retries:
                                                             return REWRITE
    if state["help_mode"] in ("full_solution", "debug") or settings.review_all_answers:
                                                             return REVIEW
    return DELIVER

def route_after_review(state) -> str:
    return REWRITE if state["review_decision"] == "revise" else DELIVER
```

Edges **only read** state. Anything that must be written (like `low_confidence`) is written by the node before the edge.

`build_baseline_graph()`: `START → retrieve → baseline_generate → END`.

---

## 3. Graph state

```python
# src/agentic_rag/graph/state.py  (continued)
import operator
from typing import Annotated, Any

from typing_extensions import Required, TypedDict  # not typing: Pydantic rejects typing.TypedDict on Python 3.11
from langchain_core.documents import Document

TRACE_RESET = "__reset__"

def trace_reducer(old: list[str] | None, new: list[str]) -> list[str]:
    """Append new trace lines. A list starting with TRACE_RESET starts a fresh trace.

    Needed because `operator.add` can never clear the list, so traces would pile up
    across turns in the same thread.
    """
    if new and new[0] == TRACE_RESET:
        return list(new[1:])
    return (old or []) + list(new)


class DocGradeDict(TypedDict):
    passed: bool          # at least one relevant document
    score: float          # relevant / total, 0..1
    relevant: int
    total: int
    reason: str           # reasons for the rejected docs, joined; fed to rewrite


class AnswerGradeDict(TypedDict):
    passed: bool          # grounded and answers_question and leak is not True and compiles is not False
    score: float          # 0..1 from the grader
    grounded: bool
    answers_question: bool
    leak: bool | None     # None when help_mode != "hint"
    compiles: bool | None # None when no code was checked
    reason: str           # why it failed; fed to rewrite and to generate on retry


class CodeCheck(TypedDict):
    ran: bool             # False if there was no code or g++ is missing
    ok: bool | None       # None when ran is False
    errors: str           # compiler stderr (max 2000 chars), or the reason it didn't run
    blocks: int           # number of C++ blocks checked


class SourceRef(TypedDict):
    n: int                # the [n] used in the answer's citations
    chunk_id: str
    title: str
    heading: str
    section: Section
    source_id: str
    doc_type: DocType
    page_start: int | None


class GraphState(TypedDict, total=False):
    # ---- input / clarification (per-turn) ----
    question: Required[str]
    clarification: str
    clarifying_question: str
    # ---- router output (per-turn) ----
    route: Route | None
    route_confidence: float
    help_mode: HelpMode | None
    complexity: Complexity | None
    is_follow_up: bool
    student_code: str
    # ---- tutoring memory (PERSISTENT across turns in a thread) ----
    current_problem: str
    hint_level: int                 # hints already delivered for current_problem, 0..max_hint_level
    # ---- retrieval loop (per-turn) ----
    search_query: str
    documents: list[Document]
    doc_grade: DocGradeDict | dict  # {} before grading
    # ---- answer loop (per-turn) ----
    answer: str
    sources: list[SourceRef]
    code_check: CodeCheck | dict
    answer_grade: AnswerGradeDict | dict
    low_confidence: bool
    retry_count: int                # ONLY rewrite_node increments it
    # ---- review (per-turn) ----
    review_decision: ReviewAction | None
    reviewer_feedback: str
    # ---- observability (per-turn) ----
    trace: Annotated[list[str], trace_reducer]
    error: str


PERSISTENT_FIELDS = frozenset({"current_problem", "hint_level"})

PER_TURN_DEFAULTS: dict[str, Any] = {
    "clarification": "", "clarifying_question": "",
    "route": None, "route_confidence": 0.0, "help_mode": None, "complexity": None,
    "is_follow_up": False, "student_code": "",
    "search_query": "", "documents": [], "doc_grade": {},
    "answer": "", "sources": [], "code_check": {}, "answer_grade": {},
    "low_confidence": False, "retry_count": 0,
    "review_decision": None, "reviewer_feedback": "",
    "error": "",
}


def new_turn_input(question: str) -> dict[str, Any]:
    """The ONLY way to start a new question. Resets every per-turn field and the trace,
    and leaves current_problem / hint_level alone. Resuming a pause uses Command(resume=...)."""
    return {"question": question, **PER_TURN_DEFAULTS, "trace": [TRACE_RESET]}
```

**Who writes which field** (anyone may read any field):

| Field | Written by |
|---|---|
| `question` | caller (`new_turn_input`); `ask_user` appends the clarification |
| `clarification`, `clarifying_question` | `ask_user`, `make_clarifying_question` (3.2) |
| `route`, `route_confidence`, `complexity`, `is_follow_up`, `student_code` | `router` (3.1) |
| `help_mode` | `router` (3.1); `solution_gate` (3.2) |
| `current_problem` | `router` (3.1), on a new problem |
| `hint_level` | `router` (3.1, reset to 0 on a new problem); `deliver` (6.2, +1 after a hint) |
| `search_query`, `retry_count` | `rewrite` (4.3) |
| `documents` | `retrieve` (4.1); `grade_docs` (4.2) keeps only the relevant ones |
| `doc_grade` | `grade_docs` (4.2) |
| `answer` | `generate` (5.1); `chat` (3.3); `review` (6.2, on edit) |
| `sources` | `generate` (5.1) |
| `code_check` | `check_code` (5.2) |
| `answer_grade` | `grade_answer` (5.3) |
| `low_confidence` | `grade_docs` (4.2); `grade_answer` (5.3) |
| `review_decision`, `reviewer_feedback` | `review` (6.2) |
| `trace` | every node, exactly one line |
| `error` | any node that catches an exception |

**Node signature (every node):**

```python
def <name>_node(state: GraphState) -> dict:   # return ONLY the keys you change, plus {"trace": ["<line>"]}
```

**Node rules:**
1. Return a partial update, never `{**state, ...}`.
2. Exactly one trace line per call (section 8).
3. Call models and the retriever through the module: `from agentic_rag import llm` → `llm.get_llm("grader")`; `from agentic_rag.retrieval import store` → `store.get_retriever(...)`.
4. No LLM call in a node that calls `interrupt()`.
5. Never run student or generated code; only `g++ -fsyntax-only`.
6. On an exception you can recover from, set `error` and return safe defaults. Don't crash the graph.

---

## 4. LLM output schemas

```python
# src/agentic_rag/graph/schemas.py
from pydantic import BaseModel, Field
from agentic_rag.graph.state import Complexity, HelpMode, Route


class RouterResult(BaseModel):
    route: Route
    help_mode: HelpMode = Field(description="Ignored unless route == 'retrieve'.")
    complexity: Complexity
    is_follow_up: bool = Field(description="True if this continues current_problem (e.g. 'another hint').")
    confidence: float = Field(ge=0, le=1)
    reason: str = Field(max_length=300)


class DocGrade(BaseModel):
    relevant: bool
    score: float = Field(ge=0, le=1)
    reason: str = Field(max_length=200)


class AnswerGrade(BaseModel):
    grounded: bool = Field(description="Every claim is supported by the numbered documents.")
    answers_question: bool
    leak: bool | None = Field(default=None, description="Hint mode only: gives away the solution.")
    score: float = Field(ge=0, le=1)
    reason: str = Field(max_length=300)


class JudgeResult(BaseModel):          # evaluation only (8.3)
    faithful: bool
    relevant: bool
    correct: bool
    hint_useful: bool | None = None    # None for non-hint answers
    hint_leaks: bool | None = None
    reason: str = Field(max_length=400)
```

`grade_answer` (5.3) turns an `AnswerGrade` plus `code_check` into an `AnswerGradeDict` (section 3). The rule-based leak check (a C++ block longer than 5 lines) overrides the LLM's `leak` when it fires.

---

## 5. Pause and resume messages

```python
# src/agentic_rag/graph/payloads.py
from typing import Literal

from typing_extensions import NotRequired, TypedDict
from agentic_rag.graph.state import CodeCheck, GateChoice, HelpMode, ReviewAction, SourceRef

# ---- what interrupt(...) is called with ----
class ClarificationPayload(TypedDict):
    kind: Literal["clarification"]
    question: str
    clarifying_question: str

class SolutionGatePayload(TypedDict):
    kind: Literal["solution_gate"]
    problem: str
    hint_level: int

class ReviewPayload(TypedDict):
    kind: Literal["review"]
    answer: str
    sources: list[SourceRef]
    help_mode: HelpMode
    code_check: CodeCheck
    low_confidence: bool
    retry_count: int

PausePayload = ClarificationPayload | SolutionGatePayload | ReviewPayload

# ---- what Command(resume=...) is called with ----
class ClarificationResume(TypedDict):
    clarification: str                  # 1..8000 chars

class GateResume(TypedDict):
    choice: GateChoice

class ReviewResume(TypedDict):
    action: ReviewAction
    edited_answer: NotRequired[str]     # required when action == "edit"
    feedback: NotRequired[str]          # required when action == "revise"
```

| Pause node | Payload | Valid resume | Invalid resume is treated as |
|---|---|---|---|
| `ask_user` | `ClarificationPayload` | `ClarificationResume` | empty clarification (the router then won't clarify again) |
| `solution_gate` | `SolutionGatePayload` | `GateResume` | `{"choice": "hint"}` (the safe default) |
| `review` | `ReviewPayload` | `ReviewResume` | `{"action": "revise", "feedback": "invalid review input"}` |

---

## 6. Chunk metadata (knowledge base hand-off: 2.1 → 2.2 → 2.3)

```python
# src/agentic_rag/ingestion/metadata.py
from typing_extensions import NotRequired, TypedDict
from agentic_rag.graph.state import Difficulty, DocType, Section

class DocMetadata(TypedDict):            # set by the loaders (2.1) on every Document
    doc_id: str                          # sha1(source_id + chapter-or-path)[:16]
    source_id: str                       # an id from data/sources.json, e.g. "cph", "cpalgo", "problems"
    title: str                           # book title, article title, rule id, or problem title
    doc_type: DocType
    url: str
    licence: str
    chapter: NotRequired[str]            # books
    page_start: NotRequired[int]         # books
    page_end: NotRequired[int]           # books
    problem_id: NotRequired[str]         # problems
    topic: NotRequired[str]              # problems
    difficulty: NotRequired[Difficulty]  # problems

class ChunkMetadata(DocMetadata):        # added by chunking (2.2) on every chunk
    chunk_id: str                        # f"{doc_id}:{chunk_index}"
    chunk_index: int
    section: Section                     # ALWAYS present; "body" unless it's a problem section
    heading: str                         # nearest heading text, "" if none
    n_tokens: int                        # tiktoken count of display_text
    display_text: str                    # the chunk without the contextual header (shown to users)
```

- The `page_content` that gets embedded = `contextual_header(metadata) + "\n\n" + display_text`. `contextual_header` joins the **non-empty** values of `title`, `chapter` and `heading` with `" › "`, and skips a value equal to the one before it. Examples: `Competitive Programmer's Handbook › Introduction › C++ code template` (book), `Pair With Target Sum › Hint 1` (problem, no chapter), `Binary Search` (article whose heading equals its title).
- Code inside a document is always fenced as ```` ```cpp ````.
- Anything under `data/eval/` is **never** indexed.

---

## 7. Function signatures (hand-offs between stages)

| Function | File | Built in | Contract |
|---|---|---|---|
| `get_llm(role: LLMRole) -> BaseChatModel` | `llm.py` | 1.1 | cached per role; `router`/`grader`/`judge` temperature 0, `generator` 0.2 |
| `get_embeddings() -> Embeddings` | `llm.py` | 1.1 | |
| `load_all(source_ids: list[str] \| None = None) -> list[Document]` | `ingestion/loaders.py` | 2.1 | every doc has `DocMetadata`; code is fenced |
| `chunk_documents(docs: list[Document]) -> list[Document]` | `ingestion/chunking.py` | 2.2 | every chunk has `ChunkMetadata` |
| `build_index(source_ids: list[str] \| None = None, limit: int \| None = None) -> dict` | `ingestion/build_index.py` | 2.2 | writes `index_dir/{index.faiss,index.pkl,index_meta.json}` atomically; returns the meta dict |
| `get_retriever(k: int \| None = None, exclude_sections: list[Section] \| None = None, doc_types: list[DocType] \| None = None, search_type: Literal["similarity","mmr"] \| None = None) -> BaseRetriever` | `retrieval/store.py` | 2.3 | over-fetches `fetch_k`; raises the errors below |
| `build_graph(checkpointer: BaseCheckpointSaver \| None = None) -> CompiledStateGraph` | `graph/builder.py` | 1.2 | default checkpointer = SQLite (after 6.1) |
| `build_baseline_graph() -> CompiledStateGraph` | `graph/builder.py` | 2.3 | |
| `extract_cpp_blocks(text: str) -> list[str]` | `tools/cpp_check.py` | 5.2 | |
| `syntax_check(code: str) -> CodeCheck` | `tools/cpp_check.py` | 5.2 | never executes code; times out |
| `get_checkpointer(kind: Literal["sqlite","memory"] = "sqlite") -> BaseCheckpointSaver` | `graph/checkpoint.py` | 6.1 | |
| `graph_config(thread_id: str) -> dict` | `graph/checkpoint.py` | 6.1 | `{"configurable": {"thread_id": thread_id}}` |
| `get_pending(graph, thread_id: str) -> PausePayload \| None` | `graph/checkpoint.py` | 6.1 | |
| `to_json_safe(update: dict) -> dict` | `api/serialize.py` | 7.1 | `Document` → `DocumentOut` (section 10) |
| `run(graph: Literal["agentic","baseline"], dataset: str, split: EvalSplit \| None = None, limit: int \| None = None) -> str` | `evaluation/harness.py` | 8.1 | returns the `run_id`; writes `RunRecord`s |

**Errors** (`src/agentic_rag/errors.py`, created in 1.2):

```python
class AgenticRagError(Exception): ...
class IndexNotFoundError(AgenticRagError): ...       # "Index not found; run agentic-rag-index"
class IndexModelMismatchError(AgenticRagError): ...  # "Index built with <x>; run agentic-rag-index"
```

---

## 8. Trace line format

`"<node>: <what happened>"`. One line per node call, at most 120 characters. The UI shows them as-is.

| Node | Example |
|---|---|
| `router` | `router: retrieve/hint (0.91, follow-up, hint 1)` |
| `chat` | `chat: small talk` · `chat: refused (out of scope)` |
| `make_clarifying_question` | `clarify: asked "Can you paste the code and the error?"` |
| `ask_user` | `clarify: user replied (412 chars)` |
| `solution_gate` | `solution_gate: student chose a hint` · `solution_gate: student confirmed full solution` |
| `retrieve` | `retrieve: 6 docs for "sliding window distinct chars" (hint filter)` |
| `grade_docs` | `grade_docs: 3/6 relevant` |
| `rewrite` | `rewrite #2: "two pointers longest substring"` |
| `generate` | `generate: hint (level 2), 4 sources` |
| `check_code` | `check_code: ok` · `check_code: 2 errors` · `check_code: skipped (no code)` |
| `grade_answer` | `grade_answer: 0.82 grounded leak=no compiles=yes` |
| `review` | `review: approved` · `review: edited` · `review: revise "add complexity"` |
| `deliver` | `deliver: sent (hint level now 2)` |

---

## 9. Settings

Read only through `from agentic_rag.config import settings`. The environment variable is the field name in upper case.

| Field | Env var | Type | Default |
|---|---|---|---|
| `llm_provider` | `LLM_PROVIDER` | `"nvidia"` \| `"openai"` | `nvidia` |
| `llm_api_key` | `LLM_API_KEY` | str | `""` |
| `llm_base_url` | `LLM_BASE_URL` | str \| None | `None` |
| `model_name` | `MODEL_NAME` | str | `nvidia/nemotron-3.5-super-vl-120b-a12b` |
| `router_model` | `ROUTER_MODEL` | str | = `model_name` |
| `grader_model` | `GRADER_MODEL` | str | = `model_name` |
| `judge_model` | `JUDGE_MODEL` | str | = `model_name` |
| `embed_model` | `EMBED_MODEL` | str | `nvidia/nemotron-3.5-embed-1b` |
| `llm_http_retries` | `LLM_HTTP_RETRIES` | int | 3 |
| `max_retries` | `MAX_RETRIES` | int | 2 |
| `max_hint_level` | `MAX_HINT_LEVEL` | int | 3 |
| `review_all_answers` | `REVIEW_ALL_ANSWERS` | bool | `true` |
| `router_confidence_threshold` | `ROUTER_CONFIDENCE_THRESHOLD` | float | 0.70 |
| `answer_groundedness_threshold` | `ANSWER_GROUNDEDNESS_THRESHOLD` | float | 0.70 |
| `top_k` | `TOP_K` | int | 4 |
| `fetch_k` | `FETCH_K` | int | 40 |
| `search_type` | `SEARCH_TYPE` | `similarity` \| `mmr` | `similarity` |
| `chunk_size` | `CHUNK_SIZE` | int | 1000 |
| `chunk_overlap` | `CHUNK_OVERLAP` | int | 150 |
| `index_dir` | `INDEX_DIR` | str | `data/index` |
| `checkpoint_path` | `CHECKPOINT_PATH` | str | `data/checkpoints.sqlite` |
| `cpp_compiler` | `CPP_COMPILER` | str | `g++` |
| `cpp_std` | `CPP_STD` | str | `c++17` |
| `compile_timeout` | `COMPILE_TIMEOUT` | int (s) | 10 |
| `cors_origins` | `CORS_ORIGINS` | comma-separated list | `http://localhost:3000` |
| `fake_mode` | `FAKE_MODE` | bool | `false` |

The scaffold's `VECTOR_STORE_DIR`, `COLLECTION_NAME`, `VECTOR_STORE`, `RETRIEVAL_SCORE_THRESHOLD` and `CHECKPOINT_DB` are **removed**.

---

## 10. HTTP API and SSE events

Base URL `http://localhost:8000`. All bodies are JSON. Errors before streaming starts use normal HTTP codes (`404` unknown thread, `422` bad body, `409` resume when nothing is pending, `409` message while a pause is pending).

```python
# src/agentic_rag/api/models.py
from typing import Any, Literal
from pydantic import BaseModel, Field

class CreateThreadResponse(BaseModel):
    thread_id: str

class MessageRequest(BaseModel):
    question: str = Field(min_length=1, max_length=8000)

class ResumeRequest(BaseModel):
    value: dict[str, Any]          # one of ClarificationResume / GateResume / ReviewResume

class StateSummary(BaseModel):     # small, UI-friendly view of GraphState
    route: str | None
    route_confidence: float
    help_mode: str | None
    hint_level: int
    retry_count: int
    max_retries: int
    max_hint_level: int
    low_confidence: bool
    code_check: dict[str, Any]

class StateResponse(BaseModel):
    summary: StateSummary
    next: list[str]                # node names waiting to run
    pending: dict[str, Any] | None # a PausePayload, or None
    trace: list[str]

class HealthResponse(BaseModel):
    ok: bool
    index_loaded: bool
    fake_mode: bool

class DocumentOut(BaseModel):      # how a Document is sent to the browser
    chunk_id: str
    title: str
    heading: str
    source_id: str
    doc_type: str
    section: str
    snippet: str                   # display_text[:300]
```

| Method & path | Request | Response |
|---|---|---|
| `POST /threads` | – | `CreateThreadResponse` |
| `POST /threads/{thread_id}/messages` | `MessageRequest` | SSE stream (runs `new_turn_input(question)`) |
| `POST /threads/{thread_id}/resume` | `ResumeRequest` | SSE stream (runs `Command(resume=value)`) |
| `GET /threads/{thread_id}/state` | – | `StateResponse` |
| `GET /health` | – | `HealthResponse` |

**SSE events**: each is `event: <name>\ndata: <one-line JSON>\n\n`. A stream always ends with exactly **one** `interrupt`, `done` or `error`.

| `event` | `data` |
|---|---|
| `node` | `{"node": "<node name>", "trace": "<the line this node added>", "summary": StateSummary, "update": {...JSON-safe partial update...}}` |
| `interrupt` | a `PausePayload` (with documents as `DocumentOut` and `sources` as `SourceRef`) |
| `done` | `{"answer": str, "sources": SourceRef[], "summary": StateSummary}` |
| `error` | `{"message": str, "node": str \| null}` |

---

## 11. TypeScript mirror (`web/lib/types.ts`, created in 7.2)

```ts
export type Route = "chat" | "clarify" | "retrieve" | "out_of_scope";
export type HelpMode = "explain" | "hint" | "full_solution" | "debug";
export type DocType = "book" | "explanation" | "guideline" | "problem";
export type Section = "statement" | "hint_1" | "hint_2" | "hint_3" | "solution" | "explanation" | "body";
export type ReviewAction = "approve" | "edit" | "revise";
export type GateChoice = "hint" | "full";

export interface CodeCheck { ran: boolean; ok: boolean | null; errors: string; blocks: number }

export interface SourceRef {
  n: number; chunk_id: string; title: string; heading: string;
  section: Section; source_id: string; doc_type: DocType; page_start: number | null;
}

export interface StateSummary {
  route: Route | null; route_confidence: number; help_mode: HelpMode | null;
  hint_level: number; retry_count: number; max_retries: number; max_hint_level: number;
  low_confidence: boolean; code_check: CodeCheck | Record<string, never>;
}

export interface ClarificationPayload { kind: "clarification"; question: string; clarifying_question: string }
export interface SolutionGatePayload { kind: "solution_gate"; problem: string; hint_level: number }
export interface ReviewPayload {
  kind: "review"; answer: string; sources: SourceRef[]; help_mode: HelpMode;
  code_check: CodeCheck; low_confidence: boolean; retry_count: number;
}
export type PausePayload = ClarificationPayload | SolutionGatePayload | ReviewPayload;

export type ResumeValue =
  | { clarification: string }
  | { choice: GateChoice }
  | { action: "approve" }
  | { action: "edit"; edited_answer: string }
  | { action: "revise"; feedback: string };

export type SSEEvent =
  | { event: "node"; data: { node: string; trace: string; summary: StateSummary; update: Record<string, unknown> } }
  | { event: "interrupt"; data: PausePayload }
  | { event: "done"; data: { answer: string; sources: SourceRef[]; summary: StateSummary } }
  | { event: "error"; data: { message: string; node: string | null } };

export interface StateResponse { summary: StateSummary; next: string[]; pending: PausePayload | null; trace: string[] }
```

---

## 12. Data file formats

### 12.1 Problem files (`data/problems/*.md` indexed; `data/eval/heldout/*.md` never indexed)
Front matter keys, exactly: `id` (`<topic>-<nnn>`, unique across both folders), `title`, `topic` (comma-separated), `difficulty` (`easy` \| `medium` \| `hard`). Body headings, exactly, in this order: `## Statement`, `## Hint 1`, `## Hint 2`, `## Hint 3`, `## Solution` (one ```` ```cpp ```` block), `## Explanation`.

### 12.2 `data/sources.json`
```json
[{"id": "cph", "title": "Competitive Programmer's Handbook", "url": "https://...", "licence": "...",
  "type": "pdf", "doc_type": "book", "skip_pages": [1, 2, 3]}]
```
`type` ∈ `pdf` · `git-md` · `local-md`.

### 12.3 Evaluation sets (`data/eval/`, one JSON object per line)
```jsonc
// router.jsonl
{"id": "r001", "question": "...", "route": "retrieve", "help_mode": "hint", "borderline": false}
// qa.jsonl
{"id": "q001", "question": "...", "help_mode": "hint", "split": "held_out",
 "gold_answer": "...", "source_ids": ["<doc_id or problem_id>"], "problem_ref": "heldout/dp-003.md",
 "clarification": null}
// judge_labels.jsonl
{"run_id": "...", "row_id": "q001", "human_faithful": true, "human_correct": true, "human_hint_useful": null}
```
`help_mode` in `router.jsonl` is `null` unless `route == "retrieve"`. `problem_ref` is `null` for non-problem rows.

### 12.4 Run records (`docs/results/runs/<run_id>.jsonl`, written by the harness)
```python
# src/agentic_rag/evaluation/records.py
class RunRecord(TypedDict):
    run_id: str; row_id: str; graph: Literal["agentic", "baseline"]; split: EvalSplit | None
    turn: int                                  # 1 for single questions; 1..3 for hint ladders
    route: Route | None; help_mode: HelpMode | None; hint_level: int; retry_count: int
    pauses_hit: list[PauseKind]
    trace: list[str]
    retrieved: list[dict]                      # [{"chunk_id", "doc_id", "section", "doc_type", "rank"}]
    answer: str; sources: list[SourceRef]
    code_check: CodeCheck | dict; answer_grade: AnswerGradeDict | dict; low_confidence: bool
    latency_ms: float; node_latency_ms: dict[str, float]
    tokens: dict[str, int]                     # {"prompt": n, "completion": n}
    error: str
```

---

## 13. How to change this contract

1. Open a PR titled `[contract] <change>`. It edits **this file** and the matching code in the **same PR**.
2. **Both** other teammates must approve it (not just one).
3. Bump the version at the top (`v1.0` → `v1.1`) and add a line to the changelog below.
4. Post it in the group chat the same day, saying what each person needs to update.

Inside your own nodes and files you can do anything. The contract only covers what crosses between people.

**Contract test:** `tests/test_contract.py` (created in 1.2) fails if the code drifts from this file. It checks that:
- every name in `names.ALL_NODES` is a node in `build_graph()`
- `PER_TURN_DEFAULTS` ∪ `PERSISTENT_FIELDS` ∪ `{"question", "trace"}` equals all `GraphState` keys
- `new_turn_input()` never contains a persistent key
- `trace_reducer` resets on `TRACE_RESET`
- each `Literal` has exactly the values listed in section 1

### Changelog
| Version | Date | Change |
|---|---|---|
| v1.0 | 2026-12-16 | First version |
| v1.1 | 2026-12-18 | Import `TypedDict`, `Required` and `NotRequired` from `typing_extensions`, not `typing`. Pydantic (used by LangGraph to build the graph's schemas) rejects `typing.TypedDict` on Python 3.11, which we support. No field or type changed. |
| v1.2 | 2026-12-19 | Contextual header (section 6): skip empty parts and a part equal to the previous one, instead of the f-string that left empty `›  ›` gaps for problems and articles. No field or type changed. |
| v1.3 | 2026-12-19 | Settings (section 9): new `llm_provider` (default `nvidia`); default chat model `nvidia/nemotron-3.5-super-vl-120b-a12b` and embedding model `nvidia/nemotron-3.5-embed-1b` on the NVIDIA API. `get_llm`/`get_embeddings` keep their signatures; structured output uses function calling. See `docs/decisions/1.1-nvidia-provider.md`. |
