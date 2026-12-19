"""Graph-to-SSE event translation."""

import json
import logging
from collections.abc import Iterator
from typing import Any

from agentic_rag.api.serialize import to_json_safe
from agentic_rag.api.state import state_summary
from agentic_rag.graph.checkpoint import get_pending, graph_config

logger = logging.getLogger(__name__)


def sse_frame(event: str, data: Any) -> str:
    payload = json.dumps(
        to_json_safe(data),
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"event: {event}\ndata: {payload}\n\n"


def graph_event_stream(graph: Any, thread_id: str, graph_input: Any) -> Iterator[str]:
    node_name = None
    try:
        for updates in graph.stream(
            graph_input,
            graph_config(thread_id),
            stream_mode="updates",
        ):
            if "__interrupt__" in updates:
                pending = get_pending(graph, thread_id)
                if pending is None:
                    raise RuntimeError("Graph interrupted without a pending payload.")
                yield sse_frame("interrupt", pending)
                return

            for node_name, update in updates.items():
                # The stream yields a node's update before that step's checkpoint is saved, so the
                # stored state is one step behind: apply this node's own update on top of it.
                # (Every StateSummary field is a plain overwrite channel; the trace reducer is not used.)
                values = {**graph.get_state(graph_config(thread_id)).values, **(update or {})}
                trace_update = update.get("trace", [])
                trace = trace_update[-1] if trace_update else ""
                yield sse_frame(
                    "node",
                    {
                        "node": node_name,
                        "trace": trace,
                        "summary": state_summary(values),
                        "update": update,
                    },
                )

        pending = get_pending(graph, thread_id)
        if pending is not None:
            yield sse_frame("interrupt", pending)
            return

        values = graph.get_state(graph_config(thread_id)).values
        yield sse_frame(
            "done",
            {
                "answer": values.get("answer", ""),
                "sources": values.get("sources", []),
                "summary": state_summary(values),
            },
        )
    except Exception as error:
        logger.exception("Graph stream failed for thread %s at node %s", thread_id, node_name)
        yield sse_frame("error", {"message": str(error), "node": node_name})
