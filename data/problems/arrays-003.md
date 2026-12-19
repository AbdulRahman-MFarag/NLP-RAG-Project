---
id: arrays-003
title: Letters-Only Palindrome
topic: strings, two pointers
difficulty: easy
---
## Statement
Read one line. Ignoring every character that is not a letter, and ignoring upper/lower case, decide whether the line reads the same forwards and backwards. Print YES or NO.

Example: for the input `Was it a car, or a cat I saw?` the output is `YES` (" / " marks a line break).

## Hint 1
Compare the first letter with the last letter, then move inwards.

## Hint 2
Use two indices, one at each end, and skip characters that are not letters.

## Hint 3
While left < right: advance left past non-letters, move right back past non-letters, compare tolower of both, then move both inwards.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    string s;
    getline(cin, s);
    int left = 0, right = (int)s.size() - 1;
    while (left < right) {
        if (!isalpha((unsigned char)s[left])) { left++; continue; }
        if (!isalpha((unsigned char)s[right])) { right--; continue; }
        if (tolower((unsigned char)s[left]) != tolower((unsigned char)s[right])) {
            cout << "NO\n";
            return 0;
        }
        left++;
        right--;
    }
    cout << "YES\n";
}
```

## Explanation
Two pointers check the palindrome in one pass without building a cleaned copy: O(n) time and O(1) extra memory. Cast to unsigned char before isalpha/tolower, because passing a negative char value to them is undefined behaviour.
