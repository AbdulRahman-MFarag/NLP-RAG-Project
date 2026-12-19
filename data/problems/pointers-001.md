---
id: pointers-001
title: A Growing Array by Hand
topic: pointers & memory, dynamic arrays
difficulty: easy
---
## Statement
Implement your own growable array with new[] and delete[] (no std::vector). It starts with capacity 1; when it is full and a new element arrives, allocate an array of twice the capacity, copy the elements over and free the old one. Read n numbers, append them all, then print the number of reallocations, the final capacity, and the elements.

Example: for the input `5 / 10 20 30 40 50` the output is `3 8 / 10 20 30 40 50` (" / " marks a line break).

## Hint 1
You need three pieces of state: a pointer to the storage, the number of elements, and the capacity.

## Hint 2
On a full append: allocate new int[2 * capacity], copy size elements, delete[] the old pointer, then switch to the new one.

## Hint 3
Wrap it in a class whose destructor calls delete[], and delete the copy constructor so two objects never free the same memory.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
class IntArray {
public:
    IntArray() : data_(new int[1]), size_(0), capacity_(1) {}
    ~IntArray() { delete[] data_; }
    IntArray(const IntArray&) = delete;             // no copies: one owner per buffer
    IntArray& operator=(const IntArray&) = delete;
    void push_back(int value) {
        if (size_ == capacity_) {
            int* bigger = new int[2 * capacity_];
            for (int i = 0; i < size_; i++) bigger[i] = data_[i];
            delete[] data_;
            data_ = bigger;
            capacity_ *= 2;
            reallocations_++;
        }
        data_[size_++] = value;
    }
    int size() const { return size_; }
    int capacity() const { return capacity_; }
    int reallocations() const { return reallocations_; }
    int operator[](int i) const { return data_[i]; }
private:
    int* data_;
    int size_;
    int capacity_;
    int reallocations_ = 0;
};
int main() {
    int n;
    cin >> n;
    IntArray a;
    for (int i = 0; i < n; i++) {
        int x;
        cin >> x;
        a.push_back(x);
    }
    cout << a.reallocations() << ' ' << a.capacity() << '\n';
    for (int i = 0; i < a.size(); i++) cout << a[i] << (i + 1 < a.size() ? ' ' : '\n');
}
```

## Explanation
Doubling makes appends amortised O(1): copying 1 + 2 + 4 + ... + n elements is less than 2n in total, while growing by a fixed amount would make n appends O(n^2). The class owns its buffer (RAII): the destructor frees it, and deleting the copy operations prevents a double delete[] (the Rule of Three). Forgetting delete[] leaks memory; using delete instead of delete[] is undefined behaviour.
