---
id: arrays-009
title: Counting Out-of-Order Pairs
topic: sorting, divide and conquer
difficulty: hard
---
## Statement
Given n integers, count the pairs (i, j) with i < j and a[i] > a[j]. n can be up to 200000, so the O(n^2) double loop is too slow.

Example: for the input `5 / 2 4 1 3 5` the output is `3` (" / " marks a line break).

## Hint 1
Split the array into halves. Pairs inside each half can be counted recursively; what about pairs that cross the middle?

## Hint 2
If both halves are sorted, the crossing pairs can be counted while merging them.

## Hint 3
During the merge, when you take b = right[j] before the remaining left elements, every remaining left element forms a pair with it: add (mid - i).

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
long long sortAndCount(vector<int>& a, vector<int>& tmp, int lo, int hi) {  // [lo, hi)
    if (hi - lo < 2) return 0;
    int mid = lo + (hi - lo) / 2;
    long long pairs = sortAndCount(a, tmp, lo, mid) + sortAndCount(a, tmp, mid, hi);
    int i = lo, j = mid, k = lo;
    while (i < mid && j < hi) {
        if (a[i] <= a[j]) tmp[k++] = a[i++];
        else {
            pairs += mid - i;  // a[i..mid) are all greater than a[j]
            tmp[k++] = a[j++];
        }
    }
    while (i < mid) tmp[k++] = a[i++];
    while (j < hi) tmp[k++] = a[j++];
    copy(tmp.begin() + lo, tmp.begin() + hi, a.begin() + lo);
    return pairs;
}
int main() {
    int n;
    cin >> n;
    vector<int> a(n), tmp(n);
    for (auto& x : a) cin >> x;
    cout << sortAndCount(a, tmp, 0, n) << '\n';
}
```

## Explanation
This is merge sort with one extra line, so it runs in O(n log n) time and O(n) memory. The count needs long long: n = 200000 gives up to about 2 * 10^10 pairs. Using `<=` in the merge means equal values are not counted, which matches the strict a[i] > a[j]. A Fenwick tree over compressed values is the other standard O(n log n) solution.
