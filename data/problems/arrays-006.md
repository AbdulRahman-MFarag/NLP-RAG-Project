---
id: arrays-006
title: Longest Stretch of Distinct Characters
topic: strings, two pointers, sliding window
difficulty: medium
---
## Statement
Given a string, print the length of the longest contiguous substring in which no character repeats.

Example: for the input `abcabcbb` the output is `3` (" / " marks a line break).

## Hint 1
Checking every substring is O(n^2) or worse. Think of a window [left, right] that only ever moves forward.

## Hint 2
Remember the last position where each character appeared.

## Hint 3
When s[right] was last seen at position p >= left, move left to p + 1; the answer is the largest right - left + 1.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    string s;
    cin >> s;
    vector<int> last(256, -1);  // last index of each byte value, -1 if not seen
    int best = 0, left = 0;
    for (int right = 0; right < (int)s.size(); right++) {
        unsigned char c = s[right];
        if (last[c] >= left) left = last[c] + 1;
        last[c] = right;
        best = max(best, right - left + 1);
    }
    cout << best << '\n';
}
```

## Explanation
Both ends of the window only move right, so the scan is O(n) with an O(1) table of 256 entries. The check `last[c] >= left` matters: a character last seen before the window started is not a repeat inside it, and jumping left backwards would be wrong.
