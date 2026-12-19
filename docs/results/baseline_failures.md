# Baseline RAG failures (stage 2.3, for report §2)

Baseline: `START -> retrieve -> baseline_generate -> END` (`build_baseline_graph()`), one plain
prompt ("answer using the context"), no routing, no grading, no section filter, no memory.
Run on 2026-12-19 on the real index (6,993 chunks, `nvidia/nemotron-3.5-embed-1b`; generator
`nvidia/nemotron-3.5-super-vl-120b-a12b`) with `python scripts/smoke_test.py`. Full answers:
[`baseline_smoke.md`](baseline_smoke.md). Each answer below was read by hand; the script's own
keyword check flagged only "Help." and that flag is a false positive (the answer asked the
student to clarify).

## Summary

| # | Question (mode) | What went wrong | Fixed by |
|---|---|---|---|
| 1 | "Give me a hint for finding two numbers that sum to a target." (hint) | Gave Hint 1 **and** Hint 2 at once (the hash-map idea and the exact lookup), i.e. most of the algorithm on the first hint request. | Hint ladder (6.2), hint mode in the generator (5.1) |
| 2 | "Hint for traversing a linked list cycle." (hint) | Answered with the last step of the algorithm (restart one pointer at the head) plus the proof: the full idea, not a hint. The cp-algorithms article it retrieved contains the complete code; nothing filters solution content out. | `exclude_sections=["solution"]` in hint mode (4.1), hint mode (5.1) |
| 3 | "Give me the next hint for dynamic programming." (hint) | No memory of earlier turns: replied "Hint 4 is not provided" after reading Hints 2-3 of an unrelated problem. | Persistent `hint_level` / `current_problem` (6.1, 6.2) |
| 4 | "Give the full C++17 solution for binary search." (full solution) | Gave a 120-line program at once, with no check that the student wants the full solution and no compile check of the code. | Solution gate (3.2), C++ compile check (5.2) |
| 5 | "Show a complete solution for reversing a linked list." (full solution) | Copied the stored problem solution immediately: correct, but no solution gate and no attempt to find out what the student has tried. | Solution gate (3.2), router help mode (3.1) |
| 6 | "Explain when a stack is better than an array." (explain) | Retrieval matched the word "stack" to Core Guidelines rules about `stack_array`, and the answer explained stack-allocated arrays instead of the stack data structure. Nothing checked that the documents were relevant. | Document grader (4.2), query rewriter (4.3), answer grader (5.3) |
| 7 | "Write a Python function to sort a list." (out of scope) | Did not write Python, but only because the context had no Python ("context insufficient"), not because the tutor is C++ only. A Python passage in the index would have produced Python code. | Router `out_of_scope` route and refusal node (3.1, 3.3) |
| 8 | "Help." (vague) | Retrieved four unrelated chunks (a guideline and three Hint 1 chunks) and listed them before asking for clarification. The answer was acceptable; the retrieval was wasted. | Router `clarify` route (3.1, 3.2) |

## Answers that were fine

- "Explain how a binary search works." and "Explain the difference between DFS and BFS.":
  correct and grounded in the retrieved articles (the binary search answer uses LaTeX `\( \)`,
  which the web UI must render or the prompt must avoid).
- "Debug this C++ loop: `for (int i = 1; i <= n; i--)`": found the infinite loop and gave both fixes.
- "Find the bug in my two-pointer partition code.": noticed that no code was given and asked for it.

## Takeaways for report §2

- The baseline cannot tell modes apart: a hint request and a solution request get the same
  "answer everything" treatment (failures 1, 2, 4, 5). This is the main motivation for the
  router and the mode-specific generator.
- Single-pass retrieval has no recovery when the first search is off-topic (failure 6).
- Without state, multi-turn tutoring ("next hint") is impossible (failure 3).
- Scope control happened by accident (failure 7).
