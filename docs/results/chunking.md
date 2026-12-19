# Chunking experiment (stage 2.2, plan step 6)

Script: `chunking_experiment.py` (Omar's local experiment script, not in the repository). Queries and labels:
`data/eval/retrieval_queries.json`. Raw outputs: `docs/results/chunking/nvidia/` and
`docs/results/chunking/minilm/` (`chunking_results.csv`, `chunking_per_query_ranks.csv`,
`chunking_mrr.png`).

## Production-model re-run (2026-12-19)

Embedding model `nvidia/nemotron-3.5-embed-1b` (production, 2048 dimensions, no chunk is
truncated), corpus parsed after Ziad's parser fixes (PRs #17, #19). Raw outputs:
`docs/results/chunking/nvidia/`. Run with `chunking_experiment.py --embedder nvidia` (about 19
minutes; cached vectors make a re-run fast).

| chunk_size | embedded text | chunks | hit@1 | hit@5 | MRR |
|---:|---|---:|---:|---:|---:|
| 500 | with header | 12,075 | 1.00 | 1.00 | **1.000** |
| 500 | without header | 12,075 | 0.80 | 0.95 | 0.875 |
| 1000 | with header | 7,026 | 0.95 | 1.00 | 0.975 |
| 1000 | without header | 7,026 | 0.90 | 1.00 | 0.933 |
| 1500 | with header | 5,078 | 1.00 | 1.00 | **1.000** |
| 1500 | without header | 5,078 | 1.00 | 1.00 | **1.000** |

Queries not ranked first by every configuration: q01 (Dijkstra), q04 (segment tree), q05
(Fenwick tree), q06 (`unique_ptr` vs `shared_ptr`). The current default (1000 + header) misses
only q06 (rank 2).

- The header never hurts and helps most at small sizes (500: 4 queries, 1000: 2 queries).
- 1500 + header wins the tie-break (fewest chunks among the perfect scores), but by one query
  over the 1000 default: within noise on 20 queries. Three configurations score perfectly, so
  this set has hit its ceiling; the 8.1 evaluation set has to decide 1000 vs 1500.
- Recommendation (see `docs/decisions/2.2-chunking.md`): `CHUNK_SIZE=1500` /
  `CHUNK_OVERLAP=225`, keeping the header; `config.py` stays at 1000 until the settings owner agrees.

## First run: MiniLM stand-in (2026-12-18)

> **Embedding model:** this run used `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions,
> 256-word-piece input limit) because there was no API key on the machine. It truncated 45%
> of the 1000-character chunks; the production-model re-run above supersedes it.

## Setup

- **Corpus:** the real parsed corpus, 735 documents from `load_all()`, 699 after `clean_documents`
  (36 too short, 0 duplicates). Sources: cph, ods, a3c5, cpalgo, guidelines.
- **Grid:** `chunk_size` 500 / 1000 / 1500 characters, `chunk_overlap` = 15% of `chunk_size`
  (75 / 150 / 225; 150 at 1000 is the current `config.py` value), embedded text
  "with header" (`page_content` = contextual header + text) or "without header" (`display_text`).
- **Queries:** 20 student-style questions about DSA and C++, covering all five sources: 5 exact-term
  queries (`RAII`, `std::unordered_map`, `unique_ptr`/`shared_ptr`, `__builtin_popcount`,
  Miller-Rabin), 4 paraphrases that never name the topic (shortest paths, Fenwick tree, scapegoat
  tree, explicit `new`/`delete`), and topic/code questions.
- **Labels:** 1 to 3 relevant **documents** (`doc_id`) per query, chosen by browsing titles,
  chapters and content. **All labels were written and saved before any retrieval was run, and
  were not changed after seeing the results.**
- **Retrieval:** each query goes through `normalize_text` (the same cleaning as the documents),
  is embedded, and every chunk is ranked by cosine similarity (unit-length vectors, dot product).
  The chunk ranking becomes a document ranking by keeping the first chunk of each `doc_id`.
- **Metrics (document level):** hit@1, hit@5 (at least one relevant document in the top k) and
  MRR (mean of 1 / rank of the first relevant document).

## Results

| chunk_size | overlap | embedded text | hit@1 | hit@5 | MRR |
|---:|---:|---|---:|---:|---:|
| 500 | 75 | with header | 0.80 | 1.00 | 0.879 |
| 500 | 75 | without header | 0.60 | 0.95 | 0.752 |
| **1000** | **150** | **with header** | **0.90** | **0.95** | **0.933** |
| 1000 | 150 | without header | 0.80 | 0.95 | 0.869 |
| 1500 | 225 | with header | 0.85 | 1.00 | 0.908 |
| 1500 | 225 | without header | 0.85 | 1.00 | 0.912 |

## Per-configuration statistics

`n_tokens` is counted with `cl100k_base` on `display_text` (without the header), as stored in
the chunk metadata. "Over MiniLM limit" is the share of embedded texts longer than MiniLM's 256
word pieces: MiniLM silently ignores everything after that point.

| chunk_size | chunks | median n_tokens | total n_tokens | over MiniLM limit (with / without header) | embedding time on CPU (with / without header) |
|---:|---:|---:|---:|---|---|
| 500 | 12,033 | 98 | 1,435,603 | 8.8% / 8.1% | 1,150 s / 1,252 s |
| 1000 | 6,722 | 200 | 1,438,864 | 44.6% / 35.7% | 763 s / 763 s |
| 1500 | 4,703 | 305 | 1,436,508 | 71.0% / 68.2% | 555 s / 554 s |

Total tokens barely change with chunk size: overlap is small, and the merge step joins small
heading pieces at every size. Fewer, larger chunks embed faster here because MiniLM's cost
depends mostly on the number of chunks once inputs are capped at 256 word pieces.

## Winner

**`chunk_size` = 1000, `chunk_overlap` = 150, embedded text with the contextual header**
(MRR 0.933, hit@1 0.90). Rule: highest MRR, ties broken by hit@5, then by fewer chunks.
This is already the default in `config.py`, so nothing changes.

## Interpretation (read before quoting the numbers)

- **20 queries is a small set.** One query moving from rank 1 to rank 2 changes MRR by 0.025;
  one hit@5 miss changes hit@5 by 0.05. 11 of the 20 queries are at rank 1 in all six
  configurations, so every difference comes from the other 9.
- **Winner vs runner-up is noise.** 1000-with-header (0.933) vs 1500-without-header (0.912):
  per query, the winner is better on 1, worse on 1 and equal on 18. Against 1500-with-header:
  better on 2, worse on 1, equal on 17. The three configurations at 1000 and 1500 cannot be
  told apart with this query set.
- **What looks real:** 500 without a header is the worst configuration (MRR 0.752; the winner
  is better on 7 queries, worse on 0). Small chunks without a header lose the context of
  which chapter or rule they come from.
- **The header helps at 500 and 1000, not at 1500.** Header vs no header, per query:
  500: better on 6, worse on 2; 1000: better on 3, worse on 0; 1500: better on 2, worse on 2.
  The direction is consistent for small and medium chunks, but 3-0 on 20 queries is not proof.
- **MiniLM truncation biases this run against large chunks.** At 1000 characters 45% of the
  header texts are cut off by MiniLM, at 1500 it is 71%. `text-embedding-3-small` reads up to
  8,191 tokens, so with it the 1500 configurations see their whole text and could do better.
  This is the main reason to re-run with the production model.
- **Document-level scoring is lenient for a3c5:** it has only 9 documents (whole chapters of up to
  412k characters), so any chunk from the right chapter counts as a hit.
- **The two hardest queries are paraphrases:** q09 (scapegoat tree, never named; rank 2 to 4)
  and q15 (avoid explicit `new`/`delete`; rank 3 to 21, rank 6 for the winner, its only hit@5
  miss). The exact-term queries (`RAII`, `std::unordered_map`, `unique_ptr`/`shared_ptr`,
  `__builtin_popcount`, Miller-Rabin) were at rank 1 or 2 in every configuration with the
  header; without it, `RAII` (500) and `unique_ptr`/`shared_ptr` (500 and 1000) fell to rank 4.
- **Not tested:** overlap values other than 15%, MMR, hybrid search, and answer quality.

## How to reproduce

```powershell
.venv\Scripts\python notebooks\omar\chunking\chunking_experiment.py
```

About 86 minutes on this machine's CPU (5,123 s with the documents read from a pickle via
`--documents-pickle`; add about 2 minutes for `load_all()`). Almost all of it is MiniLM embedding.
