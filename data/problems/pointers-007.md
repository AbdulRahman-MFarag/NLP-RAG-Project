---
id: pointers-007
title: Total Area of Mixed Shapes
topic: classes & OOP, virtual functions, smart pointers
difficulty: medium
---
## Statement
Read q shapes, each one of: "circle r", "rect w h" or "tri b h" (triangle with base b and height h). Store them in one container through a common base class, then print the total area with exactly 2 digits after the decimal point. Use pi = acos(-1).

Example: for the input `3 / circle 1 / rect 2 3 / tri 4 5` the output is `19.14` (" / " marks a line break).

## Hint 1
All shapes answer the same question, "what is your area?", in different ways: that calls for a virtual function.

## Hint 2
Write an abstract class Shape with virtual double area() const = 0 and a virtual destructor; derive Circle, Rect and Triangle.

## Hint 3
Keep vector<unique_ptr<Shape>> and push make_unique<Circle>(r) etc.; the unique_ptrs free the objects automatically.

## Solution
```cpp
#include <bits/stdc++.h>
using namespace std;
class Shape {
public:
    virtual ~Shape() = default;  // deleting through Shape* must run the derived destructor
    virtual double area() const = 0;
};
class Circle : public Shape {
public:
    explicit Circle(double r) : r_(r) {}
    double area() const override { return acos(-1.0) * r_ * r_; }
private:
    double r_;
};
class Rect : public Shape {
public:
    Rect(double w, double h) : w_(w), h_(h) {}
    double area() const override { return w_ * h_; }
private:
    double w_, h_;
};
class Triangle : public Shape {
public:
    Triangle(double b, double h) : b_(b), h_(h) {}
    double area() const override { return 0.5 * b_ * h_; }
private:
    double b_, h_;
};
int main() {
    int q;
    cin >> q;
    vector<unique_ptr<Shape>> shapes;
    while (q--) {
        string kind;
        cin >> kind;
        if (kind == "circle") {
            double r;
            cin >> r;
            shapes.push_back(make_unique<Circle>(r));
        } else if (kind == "rect") {
            double w, h;
            cin >> w >> h;
            shapes.push_back(make_unique<Rect>(w, h));
        } else {
            double b, h;
            cin >> b >> h;
            shapes.push_back(make_unique<Triangle>(b, h));
        }
    }
    double total = 0;
    for (const auto& shape : shapes) total += shape->area();
    cout << fixed << setprecision(2) << total << '\n';
}
```

## Explanation
The loop calls area() through a Shape pointer and the virtual call picks the right formula at run time, so adding a new shape never changes the loop (open/closed principle). The virtual destructor is required: without it, destroying a Circle through a Shape pointer is undefined behaviour. unique_ptr expresses single ownership, so no manual delete is needed. Each area is O(1), so the total is O(q).
