---
id: pointers-005
title: Middle Node of a Linked List
topic: linked lists, two pointers
difficulty: medium
---
## Statement
Build a singly linked list from n numbers and print the value of its middle node in a single pass, without counting the nodes first. When n is even, print the second of the two middle nodes.

Example: for the input `6 / 1 2 3 4 5 6` the output is `4` (" / " marks a line break).

## Hint 1
If one pointer moves twice as fast as another, where is the slow one when the fast one reaches the end?

## Hint 2
Start slow and fast at the head; move slow one step and fast two steps per iteration.

## Hint 3
Loop while fast != nullptr and fast->next != nullptr; slow then stops on the second middle node for even n.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
struct Node {
    int value;
    Node* next;
};
int main() {
    int n;
    cin >> n;
    vector<Node> nodes(n);  // nodes live in the vector; next pointers link them
    for (int i = 0; i < n; i++) {
        cin >> nodes[i].value;
        nodes[i].next = (i + 1 < n) ? &nodes[i + 1] : nullptr;
    }
    Node* slow = &nodes[0];
    Node* fast = &nodes[0];
    while (fast != nullptr && fast->next != nullptr) {
        slow = slow->next;
        fast = fast->next->next;
    }
    cout << slow->value << '\n';
}
```

## Explanation
The fast pointer covers 2k nodes while the slow one covers k, so slow is halfway when fast falls off the end: one pass, O(n) time, O(1) extra memory. The loop condition checks fast->next before fast->next->next, which prevents dereferencing nullptr. Storing the nodes in a vector avoids new/delete here; never push_back into that vector after taking pointers, because reallocation would invalidate them.
