"""Query rewriter node (stage 4.3)."""

from langchain_core.messages import AIMessage

from agentic_rag.graph.nodes.rewrite import clean_query, failure_reasons, rewrite_node

FAILED_DOCS = {"passed": False, "score": 0.0, "relevant": 0, "total": 2, "reason": "about Java GUIs"}
PASSED_DOCS = {"passed": True, "score": 1.0, "relevant": 2, "total": 2, "reason": "old reason"}


def rewrite(fake_llm, reply: str = "dangling pointer use after delete", **state) -> dict:
    fake_llm.set([AIMessage(content=reply)])
    return rewrite_node({"question": "My list crashes after I delete a node", **state})


def test_returns_the_new_query_and_spends_one_retry(fake_llm):
    result = rewrite(fake_llm, retry_count=0, doc_grade=FAILED_DOCS)

    assert result["search_query"] == "dangling pointer use after delete"
    assert result["retry_count"] == 1
    assert "question" not in result  # the student's question is never overwritten
    assert result["trace"] == ['rewrite #1: "dangling pointer use after delete"']


def test_prompt_has_the_previous_query_and_why_it_failed(fake_llm):
    rewrite(fake_llm, doc_grade=FAILED_DOCS, current_problem="Delete a node from a linked list")

    prompt = fake_llm.calls[0]
    assert "Previous search query: Delete a node from a linked list My list crashes" in prompt
    assert "Documents were not relevant: about Java GUIs" in prompt


def test_second_rewrite_starts_from_the_first_rewritten_query(fake_llm):
    result = rewrite(fake_llm, reply="use after free linked list", retry_count=1,
                     search_query="dangling pointer use after delete", doc_grade=FAILED_DOCS)

    assert "Previous search query: dangling pointer use after delete" in fake_llm.calls[0]
    assert result["retry_count"] == 2
    assert result["trace"] == ['rewrite #2: "use after free linked list"']


def test_failure_reasons_come_only_from_the_checks_that_failed():
    state = {
        "question": "q",
        "doc_grade": PASSED_DOCS,
        "answer_grade": {"passed": False, "reason": "gives the full code in hint mode"},
        "reviewer_feedback": "Cite the textbook section.",
    }

    reasons = failure_reasons(state)

    assert reasons == [
        "The answer failed its check: gives the full code in hint mode",
        "The teaching assistant asked for changes: Cite the textbook section.",
    ]


def test_failure_reasons_say_so_when_nothing_was_recorded():
    assert failure_reasons({"question": "q"}) == ["No reason recorded."]


def test_model_reply_is_cleaned_to_one_line_without_quotes():
    assert clean_query('"binary search lower bound"\nThis query targets...') == "binary search lower bound"
    assert clean_query("\n\n  `heap sort`  ") == "heap sort"
    assert clean_query("x" * 500) == "x" * 300


def test_empty_reply_keeps_the_previous_query_but_still_spends_a_retry(fake_llm):
    result = rewrite(fake_llm, reply="  \n ", search_query="segment tree lazy propagation", retry_count=0)

    assert result["search_query"] == "segment tree lazy propagation"
    assert result["retry_count"] == 1
