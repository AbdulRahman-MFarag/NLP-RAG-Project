"""Factories for chat and embedding clients (NVIDIA API by default, OpenAI optional)."""
from functools import cache
from typing import Literal

from langchain_nvidia_ai_endpoints import NVIDIAEmbeddings
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from agentic_rag.config import NVIDIA_BASE_URL, settings

LLMRole = Literal["router", "grader", "generator", "judge"]


class ChatOpenAICompatible(ChatOpenAI):
    """ChatOpenAI for OpenAI-compatible servers such as the NVIDIA API.

    Structured output defaults to function calling: on the NVIDIA API it returned valid,
    correct RouterResult objects, while "json_schema" mis-routed questions and LangChain's
    NVIDIA client failed (the API rejects its guided_json field). See
    docs/decisions/1.1-nvidia-provider.md.
    """

    def with_structured_output(self, schema=None, *, method="function_calling", **kwargs):
        return super().with_structured_output(schema, method=method, **kwargs)


def _require_api_key(what: str) -> None:
    if not settings.llm_api_key:
        raise RuntimeError(f"Set LLM_API_KEY in your .env file before creating {what}.")


@cache
def get_llm(role: LLMRole):
    """Chat model for one role: router, grader and judge at temperature 0, generator at 0.2."""
    _require_api_key("the LLM")

    model_by_role = {
        "router": settings.router_model,
        "grader": settings.grader_model,
        "generator": settings.model_name,
        "judge": settings.judge_model,
    }
    if role not in model_by_role:
        raise ValueError(f"Unknown LLM role: {role}")

    temperature = 0.2 if role == "generator" else 0.0
    if settings.llm_provider == "nvidia":
        return ChatOpenAICompatible(
            model=model_by_role[role],
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url or NVIDIA_BASE_URL,
            temperature=temperature,
            max_retries=settings.llm_http_retries,
        )
    return ChatOpenAI(
        model=model_by_role[role],
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        temperature=temperature,
        max_retries=settings.llm_http_retries,
    )


def get_embeddings():
    """Embedding model used for BOTH the index and the queries; they must always match."""
    _require_api_key("embeddings")
    if settings.llm_provider == "nvidia":
        # NVIDIAEmbeddings sends input_type="passage" for documents and "query" for questions,
        # which NVIDIA's retrieval models need. truncate="END" cuts over-long text instead of
        # failing. It asks the API which models exist when it is created, so it needs the network.
        return NVIDIAEmbeddings(
            model=settings.embed_model,
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url or NVIDIA_BASE_URL,
            truncate="END",
        )
    return OpenAIEmbeddings(
        model=settings.embed_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        max_retries=settings.llm_http_retries,
    )
