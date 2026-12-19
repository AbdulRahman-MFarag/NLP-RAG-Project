import importlib
import json
import logging
from types import SimpleNamespace
from uuid import UUID

from fastapi.testclient import TestClient

from agentic_rag.api.server import create_app


def test_fake_mode_works_without_provider_or_index(monkeypatch):
    def reject_real_dependency(*args, **kwargs):
        raise AssertionError("Fake mode must not access the real provider or index.")

    monkeypatch.setattr("agentic_rag.api.server.llm.get_llm", reject_real_dependency)
    monkeypatch.setattr("agentic_rag.api.server.store.get_vectorstore", reject_real_dependency)
    app = create_app(fake_mode=True)

    with TestClient(app) as client:
        health = client.get("/health")
        thread_id = client.post("/threads").json()["thread_id"]
        response = client.post(
            f"/threads/{thread_id}/messages",
            json={"question": "hi"},
        )

    assert health.status_code == 200
    assert health.json() == {"ok": True, "index_loaded": False, "fake_mode": True}
    assert _events(response.text)[-1][0] == "done"


def test_streaming_response_has_request_id_and_one_completion_log(caplog):
    with TestClient(create_app(fake_mode=True)) as client:
        thread_id = client.post("/threads").json()["thread_id"]
        with caplog.at_level(logging.INFO, logger="agentic_rag.api.middleware"):
            response = client.post(
                f"/threads/{thread_id}/messages",
                json={"question": "hi"},
            )

    request_id = response.headers["x-request-id"]
    UUID(request_id)
    lines = [line for line in caplog.text.splitlines() if "HTTP request" in line]
    stream_logs = [line for line in lines if f"thread_id={thread_id}" in line]
    assert len(stream_logs) == 1
    assert f"request_id={request_id}" in stream_logs[0]
    assert "duration_ms=" in stream_logs[0]


def test_configured_cors_origin_can_read_request_id():
    with TestClient(create_app(fake_mode=True)) as client:
        response = client.get("/health", headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "x-request-id" in response.headers["access-control-expose-headers"].lower()
    UUID(response.headers["x-request-id"])


def test_api_entry_point_starts_uvicorn_on_port_8000(monkeypatch):
    import uvicorn

    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    importlib.import_module("agentic_rag.api.server").main()

    assert calls == [
        (("agentic_rag.api.server:app",), {"host": "0.0.0.0", "port": 8000})
    ]


def test_thread_creation_returns_uuid_and_empty_state():
    app = create_app(fake_mode=True)

    with TestClient(app) as client:
        created = client.post("/threads")
        thread_id = created.json()["thread_id"]
        UUID(thread_id)
        state = client.get(f"/threads/{thread_id}/state")

    assert created.status_code == 200
    assert state.status_code == 200
    assert state.json()["pending"] is None
    assert state.json()["next"] == []
    assert state.json()["summary"]["route"] is None


def test_unknown_thread_state_returns_not_found():
    with TestClient(create_app(fake_mode=True)) as client:
        response = client.get("/threads/not-a-thread/state")

    assert response.status_code == 404


def _events(response_text: str) -> list[tuple[str, dict]]:
    events = []
    for frame in response_text.strip().split("\n\n"):
        event_line, data_line = frame.splitlines()
        events.append((event_line.removeprefix("event: "), json.loads(data_line.removeprefix("data: "))))
    return events


def test_message_stream_emits_node_updates_and_done():
    with TestClient(create_app(fake_mode=True)) as client:
        thread_id = client.post("/threads").json()["thread_id"]
        response = client.post(
            f"/threads/{thread_id}/messages",
            json={"question": "hi"},
        )

    events = _events(response.text)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert any(event == "node" and data["node"] == "router" for event, data in events)
    assert events[-1][0] == "done"
    assert events[-1][1]["answer"]


def test_raii_demo_question_returns_a_relevant_scripted_answer():
    with TestClient(create_app(fake_mode=True)) as client:
        thread_id = client.post("/threads").json()["thread_id"]
        response = client.post(
            f"/threads/{thread_id}/messages",
            json={"question": "What is RAII?"},
        )

    events = _events(response.text)
    review = events[-1][1]
    assert events[-1][0] == "interrupt"
    assert review["kind"] == "review"
    assert "RAII ties resource lifetime to object lifetime" in review["answer"]
    assert review["sources"][0]["chunk_id"] == "demo:raii"


def test_solution_gate_pause_can_resume_through_review_to_done():
    with TestClient(create_app(fake_mode=True)) as client:
        thread_id = client.post("/threads").json()["thread_id"]
        paused = client.post(
            f"/threads/{thread_id}/messages",
            json={"question": "Write the full solution for a hash table."},
        )
        pause_events = _events(paused.text)
        state = client.get(f"/threads/{thread_id}/state").json()
        resumed = client.post(
            f"/threads/{thread_id}/resume",
            json={"value": {"choice": "full"}},
        )
        review_events = _events(resumed.text)
        done = client.post(
            f"/threads/{thread_id}/resume",
            json={"value": {"action": "approve"}},
        )
        done_events = _events(done.text)

    assert pause_events[-1] == (
        "interrupt",
        {
            "kind": "solution_gate",
            "problem": "Write the full solution for a hash table.",
            "hint_level": 0,
        },
    )
    assert state["pending"]["kind"] == "solution_gate"
    assert review_events[-1][0] == "interrupt"
    assert review_events[-1][1]["kind"] == "review"
    assert done_events[-1][0] == "done"
    assert done_events[-1][1]["answer"]


def test_document_updates_are_serialized_for_the_browser():
    with TestClient(create_app(fake_mode=True)) as client:
        thread_id = client.post("/threads").json()["thread_id"]
        client.post(
            f"/threads/{thread_id}/messages",
            json={"question": "Write the full solution for a hash table."},
        )
        response = client.post(
            f"/threads/{thread_id}/resume",
            json={"value": {"choice": "full"}},
        )

    events = _events(response.text)
    retrieval = next(data for event, data in events if event == "node" and data["node"] == "retrieve")
    document = retrieval["update"]["documents"][0]
    assert document["chunk_id"] == "demo:hash-tables"
    assert document["source_id"] == "demo"
    assert document["snippet"].startswith("A hash table")
    assert "page_content" not in document
    assert "metadata" not in document


def test_resume_requires_pending_pause_and_message_rejects_paused_thread():
    with TestClient(create_app(fake_mode=True)) as client:
        thread_id = client.post("/threads").json()["thread_id"]
        no_pause = client.post(
            f"/threads/{thread_id}/resume",
            json={"value": {"choice": "hint"}},
        )
        client.post(
            f"/threads/{thread_id}/messages",
            json={"question": "My code doesn't work, can you help?"},
        )
        paused_message = client.post(
            f"/threads/{thread_id}/messages",
            json={"question": "hi"},
        )

    assert no_pause.status_code == 409
    assert paused_message.status_code == 409


def test_unknown_threads_and_invalid_messages_use_http_errors():
    with TestClient(create_app(fake_mode=True)) as client:
        unknown_message = client.post(
            "/threads/missing/messages",
            json={"question": "hi"},
        )
        unknown_resume = client.post(
            "/threads/missing/resume",
            json={"value": {"choice": "hint"}},
        )
        created_thread = client.post("/threads")
        thread_id = created_thread.json()["thread_id"]
        empty_question = client.post(
            f"/threads/{thread_id}/messages",
            json={"question": ""},
        )

    assert unknown_message.status_code == 404
    assert unknown_resume.status_code == 404
    assert created_thread.status_code == 200
    assert empty_question.status_code == 422


def test_streamed_graph_failure_is_logged_and_sent_as_error(monkeypatch, caplog):
    class ExplodingGraph:
        def get_state(self, config):
            return SimpleNamespace(values={}, next=(), tasks=())

        def stream(self, graph_input, config, stream_mode):
            yield {"router": {"trace": ["router: started"]}}
            raise RuntimeError("scripted graph failure")

    monkeypatch.setattr(
        "agentic_rag.api.server.builder.build_graph",
        lambda checkpointer: ExplodingGraph(),
    )
    caplog.set_level(logging.ERROR, logger="agentic_rag.api.streaming")
    with TestClient(create_app(fake_mode=True)) as client:
        thread_id = client.post("/threads").json()["thread_id"]
        response = client.post(
            f"/threads/{thread_id}/messages",
            json={"question": "hi"},
        )

    events = _events(response.text)
    assert events[-1] == (
        "error",
        {"message": "scripted graph failure", "node": "router"},
    )
    assert sum(name in {"interrupt", "done", "error"} for name, _ in events) == 1
    assert thread_id in caplog.text


def test_each_node_event_summary_includes_that_nodes_own_update():
    """The router event must already show the route it chose (it used to lag one step behind)."""
    with TestClient(create_app(fake_mode=True)) as client:
        thread_id = client.post("/threads").json()["thread_id"]
        response = client.post(f"/threads/{thread_id}/messages", json={"question": "hi"})

    router_events = [data for event, data in _events(response.text) if event == "node" and data["node"] == "router"]
    assert len(router_events) == 1
    summary = router_events[0]["summary"]
    assert summary["route"] == "chat"
    assert summary["route_confidence"] > 0
