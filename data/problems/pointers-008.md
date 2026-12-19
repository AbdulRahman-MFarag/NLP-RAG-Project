---
id: pointers-008
title: Stack That Knows Its Minimum
topic: stacks, design
difficulty: medium
---
## Statement
Support q commands in O(1) each: "push x", "pop" (remove the top), and "min" (print the smallest value currently in the stack). "pop" on an empty stack does nothing; "min" on an empty stack prints EMPTY.

Example: for the input `7 / push 5 / push 3 / push 7 / min / pop / pop / min` the output is `3 / 5` (" / " marks a line break).

## Hint 1
Scanning the whole stack for "min" is O(n). What could each element remember when it is pushed?

## Hint 2
Store pairs (value, minimum of the stack up to and including this element).

## Hint 3
On push x, the new pair is (x, min(x, top's minimum)); pop removes the pair, and the new top's minimum is still correct.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    int q;
    cin >> q;
    vector<pair<long long, long long>> st;  // (value, minimum so far)
    while (q--) {
        string command;
        cin >> command;
        if (command == "push") {
            long long x;
            cin >> x;
            long long m = st.empty() ? x : min(x, st.back().second);
            st.push_back({x, m});
        } else if (command == "pop") {
            if (!st.empty()) st.pop_back();
        } else {
            if (st.empty()) cout << "EMPTY\n";
            else cout << st.back().second << '\n';
        }
    }
}
```

## Explanation
A stack only changes at the top, so the minimum of everything below an element never changes while that element is there; storing it alongside makes every operation O(1) at the cost of O(n) extra memory. A second stack that only stores new minimums is the memory-saving variant.
