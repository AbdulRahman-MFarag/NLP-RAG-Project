---
id: arrays-004
title: Range Sums With Prefix Sums
topic: arrays, prefix sums
difficulty: easy
---
## Statement
Given n integers and q queries, answer each query "l r" (1-based, l <= r) with the sum of the elements from position l to position r.

Input: n and q, then the n numbers, then q lines with l and r.

Example: for the input `5 3 / 3 -1 4 1 5 / 1 3 / 2 5 / 4 4` the output is `6 / 9 / 1` (" / " marks a line break).

## Hint 1
Adding up the range for every query is too slow when n and q are both large. What could you precompute once?

## Hint 2
Store prefix[i] = sum of the first i elements, with prefix[0] = 0.

## Hint 3
The sum from l to r is prefix[r] - prefix[l - 1]; use long long because the sums can overflow int.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, q;
    cin >> n >> q;
    vector<long long> prefix(n + 1, 0);
    for (int i = 1; i <= n; i++) {
        long long x;
        cin >> x;
        prefix[i] = prefix[i - 1] + x;
    }
    while (q--) {
        int l, r;
        cin >> l >> r;
        cout << prefix[r] - prefix[l - 1] << '\n';
    }
}
```

## Explanation
Building the prefix array is O(n) and each query is O(1), so the total is O(n + q) instead of O(n * q). The extra slot prefix[0] = 0 removes the special case for l = 1. Using int for the sums is the classic bug: a million values of a million already overflow it.
