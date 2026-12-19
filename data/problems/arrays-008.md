---
id: arrays-008
title: Sort by How Often Values Appear
topic: sorting, hashing
difficulty: medium
---
## Statement
Given n integers, print them sorted so that values that appear more often come first. Values with the same frequency are ordered from smallest to largest. Every copy of a value is printed.

Example: for the input `9 / 4 6 2 6 4 4 2 9 2` the output is `2 2 2 4 4 4 6 6 9` (" / " marks a line break).

## Hint 1
You need the frequency of every value before you can compare two elements.

## Hint 2
Count with a map, then sort with a custom comparator.

## Hint 3
Compare by (higher count first, then smaller value): return count[a] != count[b] ? count[a] > count[b] : a < b.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n;
    cin >> n;
    vector<int> a(n);
    map<int, int> count;
    for (auto& x : a) {
        cin >> x;
        count[x]++;
    }
    sort(a.begin(), a.end(), [&](int x, int y) {
        if (count[x] != count[y]) return count[x] > count[y];
        return x < y;
    });
    for (int i = 0; i < n; i++) cout << a[i] << (i + 1 < n ? ' ' : '\n');
}
```

## Explanation
Counting is O(n log n) with std::map, and the sort is O(n log n) comparisons, each doing map lookups. The comparator must be a strict weak ordering: using `>=` instead of `>` breaks std::sort and can even crash it. Precomputing the counts into a vector of (count, value) pairs is a faster variant.
