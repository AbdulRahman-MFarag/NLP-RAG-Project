"""Check that the chat model and the embedding model in .env really work (makes 4 small API calls).

Run from the repo root:
    python scripts/check_llm_connection.py                # run the checks
    python scripts/check_llm_connection.py --list-models  # list the models your key can use
Exit code 0 means every check passed.

Models get retired: a "410 Gone ... end of life" error means pick a current model with
--list-models and update MODEL_NAME / EMBED_MODEL in .env.
"""
import argparse
import sys
import time

import httpx
import numpy as np

from agentic_rag import llm
from agentic_rag.config import NVIDIA_BASE_URL, settings
from agentic_rag.graph.schemas import RouterResult

PASSAGES = [
    "Binary search halves the search range at every step, so it needs O(log n) comparisons.",
    "A hash table maps keys to values in O(1) average time using a hash function.",
]
QUESTION = "How many steps does binary search need?"


def check_chat() -> str:
    """Send one short chat message to the generator model."""
    reply = llm.get_llm("generator").invoke("Reply with exactly one word: ready")
    return reply.content.strip()[:80]


def check_structured_output() -> RouterResult:
    """Ask the router model for a RouterResult, the structured output the router node needs."""
    router = llm.get_llm("router").with_structured_output(RouterResult)
    return router.invoke(
        "Classify this student question for a C++ DSA tutor. "
        "Question: 'Give me a hint for reversing a linked list in C++.'"
    )


def check_embeddings() -> dict:
    """Embed two passages and one question; report dimension, vector lengths and the best match."""
    embeddings = llm.get_embeddings()
    passage_vectors = np.array(embeddings.embed_documents(PASSAGES))
    question_vector = np.array(embeddings.embed_query(QUESTION))
    lengths = np.linalg.norm(passage_vectors, axis=1)
    cosine_scores = passage_vectors @ question_vector / (lengths * np.linalg.norm(question_vector))
    return {
        "dimension": passage_vectors.shape[1],
        "vector_lengths": [round(float(length), 4) for length in lengths],
        "best_match_is_binary_search": int(np.argmax(cosine_scores)) == 0,
        "cosine_scores": [round(float(score), 3) for score in cosine_scores],
    }


def run_check(name: str, check) -> bool:
    """Run one check, print its result and timing, and return whether it passed."""
    started = time.perf_counter()
    try:
        result = check()
    except Exception as error:  # report every failure the same way, then keep checking
        print(f"FAIL {name}: {type(error).__name__}: {str(error)[:300]}")
        return False
    print(f"ok   {name} ({time.perf_counter() - started:.1f}s): {result}")
    return True


def list_models() -> None:
    """Print every model id the API offers to this key, chat and embedding models separately."""
    base_url = settings.llm_base_url or NVIDIA_BASE_URL
    response = httpx.get(
        f"{base_url}/models",
        headers={"Authorization": f"Bearer {settings.llm_api_key}"},
        timeout=60,
    )
    response.raise_for_status()
    model_ids = sorted(model["id"] for model in response.json()["data"])
    embedding_ids = []
    other_ids = []
    for model_id in model_ids:
        if "embed" in model_id:
            embedding_ids.append(model_id)
        else:
            other_ids.append(model_id)
    print("Embedding models (EMBED_MODEL):")
    for model_id in embedding_ids:
        print("  ", model_id)
    print("Other models (chat models go in MODEL_NAME / ROUTER_MODEL / ...):")
    for model_id in other_ids:
        print("  ", model_id)


def main() -> None:
    """Run every check and exit with code 1 if any failed."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list-models", action="store_true", help="list the models your key can use")
    if parser.parse_args().list_models:
        list_models()
        return
    print(f"provider={settings.llm_provider}  chat={settings.model_name}  embeddings={settings.embed_model}")
    results = [
        run_check("chat", check_chat),
        run_check("structured output (RouterResult)", check_structured_output),
        run_check("embeddings", check_embeddings),
    ]
    if not all(results):
        sys.exit(1)
    print("All checks passed.")


if __name__ == "__main__":
    main()
