import socket
import threading
import time
from types import SimpleNamespace

import pytest
import requests

from agentic_rag import llm
from agentic_rag.config import NVIDIA_BASE_URL
from agentic_rag.graph.schemas import RouterResult

EXPECTED_ROLES = {
    "router": ("router-model", 0.0),
    "grader": ("grader-model", 0.0),
    "generator": ("generator-model", 0.2),
    "judge": ("judge-model", 0.0),
}


class RecordingClient:
    """Stands in for NVIDIAEmbeddings, which calls the network when it is created."""

    def __init__(self, **options):
        self.options = options
        self._client = SimpleNamespace(get_session_fn=requests.Session)  # like the real client


def make_settings(provider: str, api_key: str = "test-key") -> SimpleNamespace:
    """Settings with one distinct model name per role, so the tests can tell them apart."""
    return SimpleNamespace(
        llm_provider=provider,
        llm_api_key=api_key,
        llm_base_url=None,
        model_name="generator-model",
        router_model="router-model",
        grader_model="grader-model",
        judge_model="judge-model",
        llm_http_retries=3,
        embed_model="embed-model",
    )


@pytest.fixture(autouse=True)
def clear_llm_cache():
    """get_llm caches one client per role; start and end every test with an empty cache."""
    llm.get_llm.cache_clear()
    yield
    llm.get_llm.cache_clear()


@pytest.mark.parametrize("provider", ["nvidia", "openai"])
def test_roles_use_contract_models_and_temperatures(monkeypatch, provider):
    monkeypatch.setattr(llm, "settings", make_settings(provider))

    for role, (model, temperature) in EXPECTED_ROLES.items():
        model_instance = llm.get_llm(role)
        assert model_instance.model_name == model
        assert model_instance.temperature == temperature
        assert llm.get_llm(role) is model_instance


def test_nvidia_chat_uses_the_nvidia_endpoint(monkeypatch):
    monkeypatch.setattr(llm, "settings", make_settings("nvidia"))

    model_instance = llm.get_llm("generator")

    assert isinstance(model_instance, llm.ChatOpenAICompatible)
    assert model_instance.openai_api_base == NVIDIA_BASE_URL


def test_nvidia_structured_output_uses_function_calling(monkeypatch):
    monkeypatch.setattr(llm, "settings", make_settings("nvidia"))

    router = llm.get_llm("router").with_structured_output(RouterResult)

    # Function calling binds the schema as a tool; json_schema would set response_format instead.
    bound_options = router.first.kwargs
    assert "tools" in bound_options
    assert "response_format" not in bound_options


def test_nvidia_embeddings_send_the_key_and_truncate_long_text(monkeypatch):
    monkeypatch.setattr(llm, "settings", make_settings("nvidia"))
    monkeypatch.setattr(llm, "NVIDIAEmbeddings", RecordingClient)

    embeddings = llm.get_embeddings()

    assert embeddings.options == {
        "model": "embed-model",
        "api_key": "test-key",
        "base_url": NVIDIA_BASE_URL,
        "truncate": "END",
    }


def test_openai_embeddings_use_the_configured_model(monkeypatch):
    monkeypatch.setattr(llm, "settings", make_settings("openai"))

    assert llm.get_embeddings().model == "embed-model"


def test_missing_api_key_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(llm, "settings", make_settings("nvidia", api_key=""))

    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        llm.get_llm("router")
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        llm.get_embeddings()


def test_chat_requests_time_out(monkeypatch):
    monkeypatch.setattr(llm, "settings", make_settings("nvidia"))

    assert llm.get_llm("generator").request_timeout == llm.REQUEST_TIMEOUT_SECONDS


def test_nvidia_embeddings_sessions_time_out(monkeypatch):
    monkeypatch.setattr(llm, "settings", make_settings("nvidia"))
    monkeypatch.setattr(llm, "NVIDIAEmbeddings", RecordingClient)

    session = llm.get_embeddings()._client.get_session_fn()

    assert session.request.keywords["timeout"] == llm.REQUEST_TIMEOUT_SECONDS


def test_a_server_that_never_answers_fails_fast_instead_of_hanging(monkeypatch):
    """What the NVIDIA embedding endpoint did: accept the connection, then send nothing."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    accepted = []
    threading.Thread(target=lambda: accepted.append(listener.accept()), daemon=True).start()
    monkeypatch.setattr(llm, "REQUEST_TIMEOUT_SECONDS", 0.5)
    embeddings = llm.with_request_timeout(RecordingClient())

    started = time.monotonic()
    with pytest.raises(requests.exceptions.Timeout):
        embeddings._client.get_session_fn().post(f"http://127.0.0.1:{port}/v1/embeddings", json={})

    assert time.monotonic() - started < 5
    listener.close()
