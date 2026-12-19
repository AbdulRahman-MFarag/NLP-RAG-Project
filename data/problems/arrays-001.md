---
id: arrays-001
title: Pair With Target Sum
topic: arrays, hashing
difficulty: easy
---
## Statement
Given n integers and a target value, print the 0-based indices i < j of two numbers that add up to the target. If several pairs work, print the pair whose second index j is smallest. Print -1 if no pair exists.

Input: n and the target on the first line, then the n numbers.

Example: for the input `5 9 / 2 7 11 15 1` the output is `0 1` (" / " marks a line break).

## Hint 1
For each number, ask which other value would complete the target, and whether you have already seen it.

## Hint 2
A hash map from value to index answers "have I seen target - a[j]?" in O(1) on average.

## Hint 3
Scan j from left to right: if target - a[j] is in the map, print its index and j; otherwise insert a[j] -> j.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n;
    long long target;
    cin >> n >> target;
    vector<long long> a(n);
    for (auto& x : a) cin >> x;
    unordered_map<long long, int> seen;  // value -> first index where it appeared
    for (int j = 0; j < n; j++) {
        auto it = seen.find(target - a[j]);
        if (it != seen.end()) {
            cout << it->second << ' ' << j << '\n';
            return 0;
        }
        seen.emplace(a[j], j);  // emplace keeps the earliest index of a repeated value
    }
    cout << -1 << '\n';
}
```

## Explanation
Checking every pair costs O(n^2). The map turns the inner search into one lookup, so the scan is O(n) time and O(n) memory. Because the lookup happens before the insert, a number is never paired with itself, and scanning j in order finds the pair with the smallest second index. A common mistake is to insert first and then look up, which pairs a[j] with itself when 2 * a[j] equals the target.
