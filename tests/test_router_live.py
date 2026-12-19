"""Live router check (stage 3.1): 10 real questions through the real router model.

Run by hand:  pytest -m live tests/test_router_live.py -v
Needs LLM_API_KEY. The questions differ from the prompt's few-shot examples on purpose.
"""

import pytest

from agentic_rag import llm
from agentic_rag.config import settings
from agentic_rag.graph.nodes.router import router_node

pytestmark = pytest.mark.live

FENCE = "`" * 3
BUGGY_CODE = f"{FENCE}cpp\nint sum(vector<int> v) {{\n  int s;\n  for (int x : v) s += x;\n  return s;\n}}\n{FENCE}"

CASES = [
    ("good morning! who are you?", "chat", None),
    ("Who won the football world cup in 2018?", "out_of_scope", None),
    ("How do I open a TCP socket in C++ with Boost.Asio?", "out_of_scope", None),
    ("Can you debug my JavaScript quicksort? It returns undefined.", "out_of_scope", None),
    ("I need help with my homework.", "clarify", None),
    ("What is the difference between a min-heap and a max-heap?", "retrieve", "explain"),
    ("I explain things in Rust at work, but how does Dijkstra's algorithm actually work?", "retrieve", "explain"),
    ("I'm stuck on counting inversions in an array, can I get a small hint?", "retrieve", "hint"),
    ("Please give me the complete C++ code for a trie with insert and search.", "retrieve", "full_solution"),
    (f"My sum function returns garbage values, what's wrong?\n{BUGGY_CODE}", "retrieve", "debug"),
]


@pytest.fixture(autouse=True)
def needs_api_key():
    if not settings.llm_api_key:
        pytest.skip("LLM_API_KEY is not set")
    llm.get_llm.cache_clear()


@pytest.mark.parametrize(("question", "route", "help_mode"), CASES, ids=[c[0][:40] for c in CASES])
def test_router_routes_real_questions(question, route, help_mode):
    result = router_node({"question": question})

    print(result["trace"][0])
    assert result["route"] == route
    if help_mode is not None:
        assert result["help_mode"] == help_mode
