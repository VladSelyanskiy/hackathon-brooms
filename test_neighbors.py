import sys
from collections import namedtuple

Point = namedtuple("Point", "x y")

def neighbors(a, b):
    return max(abs(a.x - b.x), abs(a.y - b.y)) == 1

# Тест
p1 = Point(0, 0)
p2 = Point(1, 0)
p3 = Point(1, 1)
p4 = Point(0, 1)

print(f"p1-p2: {neighbors(p1, p2)}")  # Должно быть True
print(f"p2-p3: {neighbors(p2, p3)}")  # Должно быть True
print(f"p3-p4: {neighbors(p3, p4)}")  # Должно быть True
print(f"p4-p1: {neighbors(p4, p1)}")  # Должно быть True