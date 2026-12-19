# Similarity vs MMR search (stage 2.3)

Index: `data/index` (nvidia/nemotron-3.5-embed-1b), k = 4, fetch_k = 40, MMR lambda_mult = 0.5. Questions: the 20 hand-labelled queries in `notebooks/omar/chunking/real_queries.json`. Script: `scripts/compare_search_types.py`.

| search type | hit@4 | MRR | distinct documents in top 4 |
|---|---:|---:|---:|
| similarity | 1.00 | 0.975 | 2.20 |
| mmr | 0.95 | 0.950 | 3.80 |

**Winner: similarity** (highest MRR, then hit@4). MMR trades relevance for variety: it returns more distinct documents, which helps only if the top chunks repeat one document. `SEARCH_TYPE` in `.env` switches it without code changes.

Rank of the first relevant document per query (- = not in the top k):

| query | similarity | mmr |
|---|---:|---:|
| q01: How do I find the shortest path from one node to all others when every edge weight is non-negative? | 1 | 1 |
| q02: What is RAII in C++ and why do people keep telling me to use it? | 1 | 1 |
| q03: When should I use std::unordered_map instead of std::map? | 1 | 1 |
| q04: How does a segment tree answer range sum queries and update a single element? | 1 | 1 |
| q05: How can I keep prefix sums of an array up to date in O(log n) when its elements keep changing? | 1 | 1 |
| q06: Should I use unique_ptr or shared_ptr by default to own an object? | 2 | - |
| q07: How does a skiplist find an element in expected O(log n) time? | 1 | 1 |
| q08: How do red-black trees stay balanced after an insertion? | 1 | 1 |
| q09: Which binary search tree just rebuilds a whole subtree when the tree gets too unbalanced? | 1 | 1 |
| q10: How do I work out the time complexity of code with nested loops? | 1 | 1 |
| q11: Can you explain the prefix function used by the KMP string matching algorithm? | 1 | 1 |
| q12: How does Kruskal's algorithm use union-find to build a minimum spanning tree? | 1 | 1 |
| q13: I need short C++ code that computes the convex hull of a set of points. | 1 | 1 |
| q14: Why does a base class need a virtual destructor? | 1 | 1 |
| q15: Is it bad practice to call new and delete myself in modern C++? | 1 | 1 |
| q16: How do I count the number of 1 bits in an integer, is there something like __builtin_popcount? | 1 | 1 |
| q17: How does the dynamic programming solution for the 0/1 knapsack problem work? | 1 | 1 |
| q18: Show me a C++ implementation of a suffix array with the LCP array. | 1 | 1 |
| q19: How does linear probing handle collisions in a hash table? | 1 | 1 |
| q20: Is there a deterministic Miller-Rabin primality test for 64-bit integers? | 1 | 1 |
