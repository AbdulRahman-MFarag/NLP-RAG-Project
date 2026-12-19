---
id: arrays-002
title: Reverse the Words of a Sentence
topic: strings
difficulty: easy
---
## Statement
Read one line of text made of words separated by one or more spaces. Print the words in reverse order, separated by single spaces, with no leading or trailing spaces.

Example: for the input `the quick   brown fox` the output is `fox brown quick the` (" / " marks a line break).

## Hint 1
First get the words out of the line; the extra spaces should disappear in the process.

## Hint 2
Reading with an istringstream and the >> operator skips any amount of whitespace for you.

## Hint 3
Collect the words in a vector, then print it from the last element to the first.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    string line;
    getline(cin, line);
    istringstream in(line);
    vector<string> words;
    string word;
    while (in >> word) words.push_back(word);
    for (int i = (int)words.size() - 1; i >= 0; i--) {
        cout << words[i] << (i > 0 ? " " : "");
    }
    cout << '\n';
}
```

## Explanation
The stream does the hard part: `>>` skips leading whitespace and stops at the next space, so repeated spaces never produce empty words. Time and memory are O(length of the line). Reversing the characters of the whole line and then each word works too, but is easier to get wrong at the edges.
