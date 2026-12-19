---
id: arrays-005
title: Merge Two Sorted Lists of Numbers
topic: arrays, two pointers
difficulty: medium
---
## Statement
Given two arrays sorted in non-decreasing order, print all their elements as one sorted sequence. Do it in linear time, without calling a sort function.

Input: n and the n numbers of the first array, then m and the m numbers of the second.

Example: for the input `4 / 1 3 5 7 / 3 / 2 3 8` the output is `1 2 3 3 5 7 8` (" / " marks a line break).

## Hint 1
The smallest remaining element is always at the front of one of the two arrays.

## Hint 2
Keep one index into each array and repeatedly take the smaller front element.

## Hint 3
When one array runs out, copy the rest of the other; take from the first array on ties so equal elements keep their order.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, m;
    cin >> n;
    vector<int> a(n);
    for (auto& x : a) cin >> x;
    cin >> m;
    vector<int> b(m);
    for (auto& x : b) cin >> x;
    vector<int> merged;
    merged.reserve(n + m);
    int i = 0, j = 0;
    while (i < n && j < m) {
        if (a[i] <= b[j]) merged.push_back(a[i++]);
        else merged.push_back(b[j++]);
    }
    while (i < n) merged.push_back(a[i++]);
    while (j < m) merged.push_back(b[j++]);
    for (size_t k = 0; k < merged.size(); k++) {
        cout << merged[k] << (k + 1 < merged.size() ? ' ' : '\n');
    }
}
```

## Explanation
Every step moves one element to the output, so the merge is O(n + m) time; sorting the concatenation would be O((n + m) log(n + m)). This is exactly the merge step of merge sort. Using `<=` (not `<`) makes the merge stable.
