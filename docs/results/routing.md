# Router evaluation (stage 8.2)

Run on 2026-12-19: the router node alone (`agentic-rag-eval routes`, then
`agentic-rag-eval metrics --router-run <id>`), `ROUTER_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b`
at temperature 0. The official numbers (`data/eval/router.jsonl`, written in 8.1) are in
`docs/results/metrics.json` (`routing`) and `figures/router_confusion.png`.

## Results

| set | rows | route accuracy | help-mode accuracy | macro-F1 | borderline accuracy |
|---|---:|---:|---:|---:|---:|
| `router.jsonl` (8.1, official) | 60 | **0.70** (42 / 60) | 0.91 (29 / 32) | 0.78 | 0.53 (8 / 15) |
| `router_with_context.jsonl` | 60 | 1.00 (60 / 60) | 1.00 (32 / 32) | 1.00 | 1.00 (10 / 10) |

Both sets follow the plan's mix: chat 8, out of scope 10, clarify 10, retrieve 32 (8 per help mode).

![Router confusion matrix on router.jsonl](figures/router_confusion.png)

## What the 18 misses on `router.jsonl` are

Every route error is the same: a row labelled `retrieve` that the router sent to `clarify`
(chat, out of scope and clarify are 28 / 28). Reading them:

- **17 of 18 give the router nothing to work on.** "Debug this C++ code.", "Find the off-by-one
  error.", "Fix this compiler error." and "My C++ program segfaults." have no code; "Give me the
  full C++ solution." and "Solve this problem in C++." name no problem; "Another hint." and
  "I need a small hint." are first messages with no earlier problem. CONTRACT.md §1 defines
  `clarify` as "missing the problem, the code or the error", and the router's code guard sends a
  debug request without code to clarify by design (`docs/decisions/3.1-router.md`). On these rows
  the router does what the spec says; the labels assume a problem or code that the row does not
  contain.
- **1 is a real disagreement:** "Why does my pointer become invalid?" is labelled debug; the
  router chose explain. With no code attached, explain is defensible, but it is counted as a miss.

`router_with_context.jsonl` asks for the same kinds of help with the problem, code or error in
the message (e.g. a debug question with its code block), and the router gets all 60 right. Its
caveat: it was written by the author of the router prompt, so it shares that author's idea of a
borderline case; treat 1.00 as an upper bound.

## Next step (8.1)

Decide what each context-free row is meant to test. If it should be `retrieve`, add the problem or
code to the question (as a student would send it); if it is a first message with nothing attached,
relabel it `clarify`. Then re-run `agentic-rag-eval routes` and `metrics --router-run <id>`.
Retrieval, loop and latency metrics need full graph runs, which need NVIDIA's embedding endpoint
(down on 2026-12-19).
