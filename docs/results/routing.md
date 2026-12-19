# Router evaluation (stage 8.2)

Run on 2026-12-19: the router node alone (`agentic-rag-eval routes`, then
`agentic-rag-eval metrics --router-run router-20261219T183521Z`) over `data/eval/router.jsonl`, with
`ROUTER_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b` at temperature 0. Numbers are in
`docs/results/metrics.json` (`routing`); the figure is `figures/router_confusion.png`.

## The set

60 rows in the plan's mix (8.1 step 1): chat 8, out of scope 10 (5 not programming, 5 asking to
write or debug another language), clarify 10, retrieve 32 (8 each of explain, hint, full solution,
debug), with 10 marked borderline, e.g. a heap question from a Python user (retrieve), a JavaScript
promise question (out of scope), "help me with recursion" and "my program is too slow" with nothing
to go on (clarify), `unordered_map` vs `map` (a C++ question DSA code needs), and a `cout` compile
error (debug). None repeat the router prompt's 14 few-shot examples.

## Results

| metric | value |
|---|---:|
| route accuracy | 1.00 (60 / 60) |
| help-mode accuracy (retrieve rows) | 1.00 (32 / 32) |
| macro-F1 over the 4 routes | 1.00 |
| borderline accuracy | 1.00 (10 / 10) |

![Router confusion matrix](figures/router_confusion.png)

## How much this says

- **The set was written by the same person who wrote the router prompt.** It shares that person's
  idea of what a borderline case is, so a perfect score is an upper bound, not a guarantee. The
  next step is 20+ rows written blind by a teammate who has not read `ROUTER_PROMPT`.
- One run at temperature 0; a re-run can differ on the closest cases. The 10-question live check
  (`tests/test_router_live.py`) also scored 10 / 10 on two runs.
- The code guards are part of what is measured: for example, a debug request with no code is sent
  to clarify by the guard, whatever the model says.
- Routing needs only NVIDIA's chat model. The retrieval, loop and latency metrics need full graph
  runs from the 8.1 harness, and every such run needs the embedding endpoint, which was down on
  2026-12-19 (`DEGRADED function cannot be invoked`).
