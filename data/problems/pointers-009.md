---
id: pointers-009
title: Least Recently Used Cache
topic: linked lists, hashing, design
difficulty: hard
---
## Statement
Implement a cache with a fixed capacity and two commands, both O(1) on average: "get k" prints the value stored for key k (or -1) and marks k as just used; "put k v" stores v under k and marks it as just used. When a put would exceed the capacity, first evict the key that was used least recently.

Input: the capacity and q, then q commands.

Example: for the input `2 7 / put 1 1 / put 2 2 / get 1 / put 3 3 / get 2 / get 3 / get 1` the output is `1 / -1 / 3 / 1` (" / " marks a line break).

## Hint 1
You need fast lookup by key AND a fast way to find and move the least recently used entry.

## Hint 2
Keep a doubly linked list ordered from most to least recently used, plus a hash map from key to the list node.

## Hint 3
std::list::splice moves a node to the front in O(1) without invalidating iterators, so the map can store list iterators.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
class LRUCache {
public:
    explicit LRUCache(size_t capacity) : capacity_(capacity) {}
    int get(int key) {
        auto it = where_.find(key);
        if (it == where_.end()) return -1;
        order_.splice(order_.begin(), order_, it->second);  // move to front, O(1)
        return it->second->second;
    }
    void put(int key, int value) {
        auto it = where_.find(key);
        if (it != where_.end()) {
            it->second->second = value;
            order_.splice(order_.begin(), order_, it->second);
            return;
        }
        if (order_.size() == capacity_) {
            where_.erase(order_.back().first);  // least recently used is at the back
            order_.pop_back();
        }
        order_.emplace_front(key, value);
        where_[key] = order_.begin();
    }
private:
    size_t capacity_;
    list<pair<int, int>> order_;                              // (key, value), most recent first
    unordered_map<int, list<pair<int, int>>::iterator> where_;
};
int main() {
    size_t capacity;
    int q;
    cin >> capacity >> q;
    LRUCache cache(capacity);
    while (q--) {
        string command;
        int key;
        cin >> command >> key;
        if (command == "get") {
            cout << cache.get(key) << '\n';
        } else {
            int value;
            cin >> value;
            cache.put(key, value);
        }
    }
}
```

## Explanation
The hash map finds a key in O(1) on average and the list reorders entries in O(1): splice relinks nodes instead of copying them, and std::list iterators stay valid when other nodes move. Evicting erases the key from the map before popping the node, because order_.back() is gone after pop_back. A get must also count as a use, which is the most common bug.
