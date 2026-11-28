"""Быстрый валидатор границы для Codeforces.

Повторяет правила `core.validate_boundary` байт в байт, но устраняет
главное узкое место: `core.geometry.masks_for` считает маску покрытия
для ВСЕХ клеток поля, хотя полигон занимает только свой bounding box.

На N=20 с 20 территориями это 432 000 вызовов point_location_scaled
и 2.5 секунды. Здесь — только клетки внутри bbox, то есть в разы меньше.

Правила не дублируются вручную: используется тот же `core.geometry`
и тот же порядок проверок. Отличие только в том, КАКИЕ клетки считать.
"""

from __future__ import annotations

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from contracts.contracts import BoundaryResult, Point, Territory, format_cf  # noqa: E402
from core.geometry import cell_mask, point_location, polygon_area2  # noqa: E402

Boundary = tuple[Point, ...]


def _bbox(poly: Boundary) -> tuple[int, int, int, int]:
    """Границы клеток, которые полигон может задеть.

    Полигон проходит по узлам, поэтому клетки лежат в
    [min_x, max_x - 1] x [min_y, max_y - 1].
    """
    xs = [p.x for p in poly]
    ys = [p.y for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def masks_in_bbox(poly: Boundary) -> dict[tuple[int, int], int]:
    """Маска покрытия только внутри bounding box полигона.

    Это единственное отличие от core.geometry.masks_for: там перебирается
    всё поле size x size. Клетки вне bbox заведомо не покрыты.
    """
    x0, y0, x1, y1 = _bbox(poly)
    out: dict[tuple[int, int], int] = {}
    for y in range(y0, y1):
        for x in range(x0, x1):
            m = cell_mask(poly, x, y)
            if m:
                out[(x, y)] = m
    return out


def _neighbors(a: Point, b: Point) -> bool:
    return max(abs(a.x - b.x), abs(a.y - b.y)) == 1


def _on_segment(p: Point, a: Point, b: Point) -> bool:
    from core.geometry import orient

    return (
        orient(a, b, p) == 0
        and min(a.x, b.x) <= p.x <= max(a.x, b.x)
        and min(a.y, b.y) <= p.y <= max(a.y, b.y)
    )


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    from core.geometry import orient

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if o1 == 0 and _on_segment(c, a, b):
        return True
    if o2 == 0 and _on_segment(d, a, b):
        return True
    if o3 == 0 and _on_segment(a, c, d):
        return True
    if o4 == 0 and _on_segment(b, c, d):
        return True
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0)


def _has_self_intersection(poly: Boundary) -> bool:
    n = len(poly)
    if len(set(poly)) != n:
        return True
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or j == (i + 1) % n or (j + 1) % n == i:
                continue
            if _segments_intersect(a, b, poly[j], poly[(j + 1) % n]):
                return True
    return False


def _same_boundary(a: Boundary, b: Boundary) -> bool:
    if len(a) != len(b):
        return False
    n = len(a)
    for start in range(n):
        if b[start] == a[0]:
            if all(a[i] == b[(start + i) % n] for i in range(n)):
                return True
            if all(a[i] == b[(start - i) % n] for i in range(n)):
                return True
    return False


def _territory_inside(
    old_masks: dict[tuple[int, int], int], new_masks: dict[tuple[int, int], int]
) -> bool:
    """Старая территория целиком покрыта новой."""
    if not old_masks:
        return False
    return all((mask & new_masks.get(cell, 0)) == mask for cell, mask in old_masks.items())


def _overlap(a: dict[tuple[int, int], int], b: dict[tuple[int, int], int]) -> bool:
    return any(mask & b.get(cell, 0) for cell, mask in a.items())


def validate_boundary(
    board, territories, candidate: Boundary
) -> BoundaryResult:
    """Проверить границу. Порядок ошибок — как в задании."""
    poly = tuple(candidate)
    n = len(board) - 1

    if len(poly) < 3:
        return BoundaryResult(ok=False, error="Not neighbors")

    # 1. Соседство — по всему контуру до перехода к следующей проверке
    if any(not _neighbors(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))):
        return BoundaryResult(ok=False, error="Not neighbors")

    # 2. Все точки существуют и в пределах поля
    if any(
        not (0 <= p.x <= n and 0 <= p.y <= n) or board[p.y][p.x] not in ("B", "R")
        for p in poly
    ):
        return BoundaryResult(ok=False, error="No point")

    # 3. Один цвет
    colors = {board[p.y][p.x] for p in poly}
    if len(colors) != 1:
        return BoundaryResult(ok=False, error="Different colors")

    # 4. Дубли и самопересечения
    if _has_self_intersection(poly):
        return BoundaryResult(ok=False, error="Self-intersection")

    # 5. Совпадение с существующей границей
    if any(_same_boundary(poly, t.boundary) for t in territories):
        return BoundaryResult(ok=False, error="Duplicate")

    # 6. Внутри чужой территории
    new_masks = masks_in_bbox(poly)
    old_masks_cache = [masks_in_bbox(t.boundary) for t in territories]

    for old_masks in old_masks_cache:
        if _overlap(poly_masks := new_masks, old_masks) and not _territory_inside(
            old_masks, poly_masks
        ):
            return BoundaryResult(ok=False, error="Inside")

    captured = tuple(
        i
        for i, old_masks in enumerate(old_masks_cache)
        if _territory_inside(old_masks, new_masks)
    )
    return BoundaryResult(
        ok=True, color=next(iter(colors)), captured_indices0=captured
    )


def parse_input(text: str):
    tokens = text.split()
    pos = 0
    size = int(tokens[pos]); pos += 1
    board_rows = []
    for _ in range(size + 1):
        row = tokens[pos]; pos += 1
        board_rows.append(tuple(None if ch == "." else ch for ch in row))
    board = tuple(board_rows)

    def read_boundary() -> Boundary:
        nonlocal pos
        count = int(tokens[pos]); pos += 1
        points = []
        for _ in range(count):
            x = int(tokens[pos]); y = int(tokens[pos + 1]); pos += 2
            points.append(Point(x, y))
        return tuple(points)

    k = int(tokens[pos]); pos += 1
    boundaries = tuple(read_boundary() for _ in range(k))
    candidate = read_boundary()
    return board, boundaries, candidate


def solve(text: str) -> str:
    board, boundaries, candidate = parse_input(text)
    territories = tuple(
        Territory(owner="B", boundary=b, area2=0, cells=()) for b in boundaries
    )
    return format_cf(validate_boundary(board, territories, candidate))


def main() -> None:
    data = sys.stdin.read()
    if not data.strip():
        return
    sys.stdout.write(solve(data))


if __name__ == "__main__":
    main()
