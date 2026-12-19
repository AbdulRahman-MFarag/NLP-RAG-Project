---
id: arrays-010
title: Smallest Truck Capacity
topic: sorting & searching, binary search on the answer
difficulty: hard
---
## Statement
Packages with weights w1..wn must be shipped in the given order over at most d days. Each day the truck takes the next packages in order as long as their total weight does not exceed its capacity. Print the smallest capacity that ships everything within d days.

Input: n and d, then the n weights.

Example: for the input `10 5 / 1 2 3 4 5 6 7 8 9 10` the output is `15` (" / " marks a line break).

## Hint 1
If a capacity works, every larger capacity also works. That monotonic yes/no property is the key.

## Hint 2
Binary search on the capacity itself, between max(w) and sum(w).

## Hint 3
For a candidate capacity, count days greedily: start a new day whenever the next package would overflow the current load. It works if days <= d.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int daysNeeded(const vector<long long>& w, long long capacity) {
    int days = 1;
    long long load = 0;
    for (long long x : w) {
        if (load + x > capacity) {
            days++;
            load = 0;
        }
        load += x;
    }
    return days;
}
int main() {
    int n, d;
    cin >> n >> d;
    vector<long long> w(n);
    for (auto& x : w) cin >> x;
    long long lo = *max_element(w.begin(), w.end());
    long long hi = accumulate(w.begin(), w.end(), 0LL);
    while (lo < hi) {  // smallest capacity with daysNeeded <= d
        long long mid = lo + (hi - lo) / 2;
        if (daysNeeded(w, mid) <= d) hi = mid;
        else lo = mid + 1;
    }
    cout << lo << '\n';
}
```

## Explanation
The greedy check is O(n) and the search tries O(log(sum of weights)) capacities, so the total is O(n log S). The lower bound max(w) matters: a smaller capacity cannot carry the heaviest package at all, and the greedy count would loop forever or lie. This "binary search on the answer" pattern applies whenever feasibility is monotonic in the answer.
