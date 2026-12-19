---
id: arrays-900
title: Running Maximum
topic: arrays
difficulty: easy
---
## Statement
Read n integers and print, for every position i, the largest value among the first i + 1 numbers.

## Hint 1
The answer for position i only depends on the answer for position i - 1 and the new number.

## Hint 2
Keep one variable that holds the largest value seen so far.

## Hint 3
Start the variable at the first number, then update it with max(best, a[i]) before printing.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n;
    cin >> n;
    long long best = LLONG_MIN;
    for (int i = 0; i < n; i++) {
        long long x;
        cin >> x;
        best = max(best, x);
        cout << best << (i + 1 < n ? ' ' : '\n');
    }
}
```

## Explanation
Each answer extends the previous one by a single comparison, so the whole scan is O(n) time and
O(1) extra space. Starting from LLONG_MIN (not 0) keeps the answer right when every number is negative.
