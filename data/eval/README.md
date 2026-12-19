# Evaluation datasets

`router.jsonl` contains routing cases. `qa.jsonl` contains in-corpus and held-out QA rows.

- Run `python scripts/validate_eval_datasets.py data/eval/router.jsonl data/eval/qa.jsonl`
  before evaluation.
- Files under `data/eval/heldout/` must never be included in the knowledge index.
- Held-out statements and problem identifiers must not appear in index metadata or chunks.

## Human labels for the evaluation judge

Create `judge_labels.jsonl` only after independently labelling the same 30 evaluated response
rows, including at least 10 hint rows, by two reviewers. Each line uses the QA `row_id`:

```json
{"row_id":"in-011","reviewers":{"reviewer_a":{"faithful":true,"correct":true,"hint_useful":true},"reviewer_b":{"faithful":true,"correct":false,"hint_useful":true}}}
```

For non-hint rows, set `hint_useful` to `null`. The report computes agreement and Cohen's κ
between the model judge and each reviewer separately. Do not copy model-judge outputs into the
human-label file; settle reviewer disagreements separately.
