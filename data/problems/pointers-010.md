---
id: pointers-010
title: Evaluate an Arithmetic Expression
topic: stacks, parsing
difficulty: hard
---
## Statement
Evaluate an expression with non-negative integers, + - * /, and parentheses, given on one line (it may contain spaces). * and / bind tighter than + and -, operators of equal precedence are applied left to right, and / is integer division that truncates toward zero. Print the result; the input never divides by zero.

Example: for the input `2 * (3 + 4) - 10 / 3` the output is `11` (" / " marks a line break).

## Hint 1
Precedence means you sometimes cannot apply an operator until you have seen what follows it.

## Hint 2
Use two stacks: one of numbers and one of operators (the idea behind Dijkstra's shunting-yard algorithm).

## Hint 3
Before pushing an operator, apply every operator on the stack with greater or equal precedence; "(" is pushed directly and ")" applies operators back to the matching "(".

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int precedence(char op) { return (op == '+' || op == '-') ? 1 : 2; }
void applyTop(stack<long long>& values, stack<char>& ops) {
    long long right = values.top(); values.pop();
    long long left = values.top(); values.pop();
    char op = ops.top(); ops.pop();
    if (op == '+') values.push(left + right);
    else if (op == '-') values.push(left - right);
    else if (op == '*') values.push(left * right);
    else values.push(left / right);  // C++ integer division truncates toward zero
}
int main() {
    string s;
    getline(cin, s);
    stack<long long> values;
    stack<char> ops;
    for (size_t i = 0; i < s.size(); i++) {
        char c = s[i];
        if (c == ' ') continue;
        if (isdigit((unsigned char)c)) {
            long long number = 0;
            while (i < s.size() && isdigit((unsigned char)s[i])) number = number * 10 + (s[i++] - '0');
            i--;  // the for loop will step past the last digit
            values.push(number);
        } else if (c == '(') {
            ops.push(c);
        } else if (c == ')') {
            while (ops.top() != '(') applyTop(values, ops);
            ops.pop();  // discard the "("
        } else {
            while (!ops.empty() && ops.top() != '(' && precedence(ops.top()) >= precedence(c)) {
                applyTop(values, ops);
            }
            ops.push(c);
        }
    }
    while (!ops.empty()) applyTop(values, ops);
    cout << values.top() << '\n';
}
```

## Explanation
Each number and operator is pushed and popped once, so evaluation is O(n). Applying operators of *equal* precedence before pushing (the `>=`) is what makes 8 - 3 - 2 equal 3 instead of 7: left-to-right associativity. Reading multi-digit numbers needs the `i--` fix-up, a frequent off-by-one bug. Unary minus is not supported; it needs one more rule.
