---
id: arrays-007
title: First Occurrence in a Sorted Array
topic: sorting & searching, binary search
difficulty: medium
---
## Statement
Given a sorted array of n integers and q values, print for each value the 0-based index of its first occurrence, or -1 if it does not appear. Write the binary search yourself.

Input: n and q, the n sorted numbers, then the q values.

Example: for the input `7 4 / 1 2 2 2 5 7 7 / 2 / 7 / 3 / 1` the output is `1 / 5 / -1 / 0` (" / " marks a line break).

## Hint 1
A plain binary search finds some occurrence, not necessarily the first one.

## Hint 2
Search for the first index whose element is >= the value (a lower bound).

## Hint 3
Keep a half-open range [lo, hi): if a[mid] < x then lo = mid + 1, else hi = mid. At the end check lo < n and a[lo] == x.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int firstAtLeast(const vector<int>& a, int x) {
    int lo = 0, hi = (int)a.size();  // answer is in [lo, hi]
    while (lo < hi) {
        int mid = lo + (hi - lo) / 2;
        if (a[mid] < x) lo = mid + 1;
        else hi = mid;
    }
    return lo;
}
int main() {
    int n, q;
    cin >> n >> q;
    vector<int> a(n);
    for (auto& v : a) cin >> v;
    while (q--) {
        int x;
        cin >> x;
        int i = firstAtLeast(a, x);
        cout << (i < n && a[i] == x ? i : -1) << '\n';
    }
}
```

## Explanation
Each query halves the range, so it costs O(log n). The half-open range never skips the answer: when a[mid] >= x the answer is mid or to its left, so hi = mid keeps it. `lo + (hi - lo) / 2` avoids the overflow of `(lo + hi) / 2` on huge arrays. std::lower_bound does the same thing in the standard library.
