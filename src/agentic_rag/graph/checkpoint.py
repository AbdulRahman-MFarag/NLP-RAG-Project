"""Conversation memory (stage 6.1): where graph state is saved between turns, and how to read a pause.

A thread is one conversation. Every invoke with the same thread_id continues it: persistent fields
(current_problem, hint_level) carry over, new_turn_input() resets the per-turn ones, and a paused
graph (interrupt) waits in the checkpoint until Command(resume=...) arrives.

Decision record: docs/decisions/6.1-checkpointer.md.
"""

import sqlite3
from pathlib import Path
from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph.state import CompiledStateGraph

from agentic_rag.config import settings
from agentic_rag.graph.payloads import PausePayload


def get_checkpointer(kind: Literal["sqlite", "memory"] = "sqlite") -> BaseCheckpointSaver:
    """A SQLite checkpointer at settings.checkpoint_path (survives restarts), or an in-memory one."""
    if kind == "memory":
        return MemorySaver()
    if kind != "sqlite":
        raise ValueError(f"kind must be 'sqlite' or 'memory', got {kind!r}")
    path = Path(settings.checkpoint_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # FastAPI runs sync endpoints in a thread pool, so the connection is used from several threads.
    # SqliteSaver serialises access with its own lock, which makes that safe.
    connection = sqlite3.connect(str(path), check_same_thread=False)
    return SqliteSaver(connection)


def graph_config(thread_id: str) -> dict:
    """The config that selects one conversation thread in invoke, stream and get_state."""
    return {"configurable": {"thread_id": thread_id}}


def get_pending(graph: CompiledStateGraph, thread_id: str) -> PausePayload | None:
    """The payload the thread is paused on (what interrupt() was called with), or None."""
    snapshot = graph.get_state(graph_config(thread_id))
    for task in snapshot.tasks:
        if task.interrupts:
            return task.interrupts[0].value
    return None
