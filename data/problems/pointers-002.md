---
id: pointers-002
title: Reverse a Singly Linked List
topic: linked lists, pointers
difficulty: easy
---
## Statement
Build a singly linked list from n numbers (in input order), reverse it in place by changing the next pointers, and print the reversed list. Free every node at the end.

Example: for the input `5 / 1 2 3 4 5` the output is `5 4 3 2 1` (" / " marks a line break).

## Hint 1
Walk the list once and make every node point to the node before it.

## Hint 2
You need three pointers: prev (starts as nullptr), current, and next (saved before you overwrite current->next).

## Hint 3
Loop: next = cur->next; cur->next = prev; prev = cur; cur = next. When cur is nullptr, prev is the new head.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
struct Node {
    int value;
    Node* next;
};
Node* reverseList(Node* head) {
    Node* prev = nullptr;
    Node* cur = head;
    while (cur != nullptr) {
        Node* next = cur->next;  // save it before overwriting
        cur->next = prev;
        prev = cur;
        cur = next;
    }
    return prev;
}
int main() {
    int n;
    cin >> n;
    Node* head = nullptr;
    Node* tail = nullptr;
    for (int i = 0; i < n; i++) {
        int x;
        cin >> x;
        Node* node = new Node{x, nullptr};
        if (head == nullptr) head = node;
        else tail->next = node;
        tail = node;
    }
    head = reverseList(head);
    for (Node* p = head; p != nullptr; p = p->next) cout << p->value << (p->next ? ' ' : '\n');
    while (head != nullptr) {
        Node* next = head->next;
        delete head;
        head = next;
    }
}
```

## Explanation
Each node is visited once, so reversing is O(n) time and O(1) extra memory. The saved `next` pointer is the whole trick: after `cur->next = prev` the rest of the list would otherwise be lost. Freeing the list also needs a saved next pointer, because a node's fields must not be read after delete.
