"""Run records: one line of docs/results/runs/<run_id>.jsonl per question and turn (CONTRACT.md §12.4).

The 8.1 harness writes them; the 8.2 metrics and the 8.3 report read them.
"""

from typing import Literal

from typing_extensions import TypedDict

from agentic_rag.graph.state import (
    AnswerGradeDict,
    CodeCheck,
    EvalSplit,
    HelpMode,
    PauseKind,
    Route,
    SourceRef,
)


class RunRecord(TypedDict):
    run_id: str
    row_id: str
    graph: Literal["agentic", "baseline"]
    split: EvalSplit | None
    turn: int  # 1 for single questions; 1..3 for hint ladders
    route: Route | None
    help_mode: HelpMode | None
    hint_level: int
    retry_count: int
    pauses_hit: list[PauseKind]
    trace: list[str]
    retrieved: list[dict]  # [{"chunk_id", "doc_id", "section", "doc_type", "rank"}]
    answer: str
    sources: list[SourceRef]
    code_check: CodeCheck | dict
    answer_grade: AnswerGradeDict | dict
    low_confidence: bool
    latency_ms: float
    node_latency_ms: dict[str, float]
    tokens: dict[str, int]  # {"prompt": n, "completion": n}
    error: str
