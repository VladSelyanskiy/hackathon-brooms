import sys
from collections import namedtuple

Point = namedtuple("Point", "x y")

def debug_validate():
    # Простая отладочная функция
    tokens = "2 BR .. .. 0 1 3 0 0 1 0 1 0".split()
    pos = 0
    
    size = int(tokens[pos]); pos += 1
    print(f"Size: {size}")
    
    board = []
    for _ in range(size + 1):
        row = tokens[pos]; pos += 1
        board.append(tuple(None if ch == "." else ch for ch in row))
        print(f"Board row {len(board)-1}: {board[-1]}")
    
    k = int(tokens[pos]); pos += 1
    print(f"K: {k}")
    
    def read_boundary():
        nonlocal pos
        count = int(tokens[pos]); pos += 1
        print(f"Boundary count: {count}")
        pts = []
        for _ in range(count):
            x = int(tokens[pos]); y = int(tokens[pos + 1]); pos += 2
            pts.append(Point(x, y))
            print(f"Point: ({x}, {y})")
        return tuple(pts)
    
    boundaries = [read_boundary() for _ in range(k)]
    candidate = read_boundary()
    
    print(f"Boundaries: {boundaries}")
    print(f"Candidate: {candidate}")

if __name__ == "__main__":
    debug_validate()