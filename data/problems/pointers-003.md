---
id: pointers-003
title: Balanced Brackets
topic: stacks
difficulty: easy
---
## Statement
Read a string made of the characters ()[]{}. Print YES if every bracket is closed by the matching bracket in the right order, and NO otherwise.

Example: for the input `{[()()]}` the output is `YES` (" / " marks a line break).

## Hint 1
The bracket that must close next is always the most recently opened one that is still open.

## Hint 2
Push opening brackets on a stack; on a closing bracket, the top of the stack must be its partner.

## Hint 3
Fail on a closing bracket with an empty stack or the wrong partner on top; at the end the stack must be empty.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    string s;
    cin >> s;
    map<char, char> partner = {{')', '('}, {']', '['}, {'}', '{'}};
    stack<char> open;
    for (char c : s) {
        if (c == '(' || c == '[' || c == '{') {
            open.push(c);
        } else {
            if (open.empty() || open.top() != partner[c]) {
                cout << "NO\n";
                return 0;
            }
            open.pop();
        }
    }
    cout << (open.empty() ? "YES" : "NO") << '\n';
}
```

## Explanation
Every character is pushed or popped at most once, so the check is O(n) time and O(n) memory. Both failure checks are needed: "(]" fails on the wrong partner, "((" fails only at the end because something is still open. Counting brackets instead of using a stack accepts the wrong string "([)]".
