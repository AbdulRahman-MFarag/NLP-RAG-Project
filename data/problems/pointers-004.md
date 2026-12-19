---
id: pointers-004
title: Ticket Counter Queue
topic: queues
difficulty: easy
---
## Statement
Simulate a ticket counter line. Process q commands: "join name" adds a person to the back, "serve" removes the person at the front and prints their name, and "next" prints the front person's name without removing them. If the line is empty, "serve" and "next" print EMPTY.

Example: for the input `6 / join ana / join bob / next / serve / serve / serve` the output is `ana / ana / bob / EMPTY` (" / " marks a line break).

## Hint 1
The first person to join is the first to be served: that is a FIFO queue.

## Hint 2
std::queue<string> gives push (back), front and pop (front).

## Hint 3
Check empty() before calling front() or pop(); both are undefined behaviour on an empty queue.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    int q;
    cin >> q;
    queue<string> line;
    while (q--) {
        string command;
        cin >> command;
        if (command == "join") {
            string name;
            cin >> name;
            line.push(name);
        } else if (line.empty()) {
            cout << "EMPTY\n";
        } else {
            cout << line.front() << '\n';
            if (command == "serve") line.pop();
        }
    }
}
```

## Explanation
Every command is O(1), so q commands cost O(q). std::queue is an adapter over std::deque that only exposes the FIFO operations, which documents the intent better than a raw vector (where removing the front is O(n)).
