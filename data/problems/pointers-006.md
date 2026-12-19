---
id: pointers-006
title: Where Does the Cycle Start?
topic: linked lists, two pointers
difficulty: medium
---
## Statement
A linked list has n nodes with indices 0..n-1. The last node's next pointer goes to node p, or to nullptr when p = -1. Using O(1) extra memory, print the index of the node where the cycle starts, or -1 if there is no cycle.

Input: n and p.

Example: for the input `6 2` the output is `2` (" / " marks a line break).

## Hint 1
A fast and a slow pointer inside a cycle must eventually meet.

## Hint 2
Floyd's method: move slow by 1 and fast by 2 until they meet or fast reaches nullptr.

## Hint 3
After they meet, restart one pointer at the head and move both by 1; they meet again exactly at the cycle start.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
struct Node {
    int index;
    Node* next;
};
int main() {
    int n, p;
    cin >> n >> p;
    vector<Node> nodes(n);
    for (int i = 0; i < n; i++) nodes[i] = {i, i + 1 < n ? &nodes[i + 1] : nullptr};
    if (p >= 0) nodes[n - 1].next = &nodes[p];
    Node* slow = &nodes[0];
    Node* fast = &nodes[0];
    while (fast != nullptr && fast->next != nullptr) {
        slow = slow->next;
        fast = fast->next->next;
        if (slow == fast) {
            Node* finder = &nodes[0];
            while (finder != slow) {
                finder = finder->next;
                slow = slow->next;
            }
            cout << finder->index << '\n';
            return 0;
        }
    }
    cout << -1 << '\n';
}
```

## Explanation
If the cycle starts after a nodes and has length c, the meeting point is a steps (mod c) before the start, so walking a steps from both the head and the meeting point lands both on the start. Time is O(n) and extra memory O(1); a hash set of visited nodes is simpler but uses O(n) memory.
