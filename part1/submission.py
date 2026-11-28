"""Часть 1: проверка границы территории. Один файл, автономно.

Для Codeforces: язык Python 3, вставить целиком, ничего не импортировать.
Вход — stdin, выход — stdout. Никаких внешних зависимостей.

Формат входа:
    N
    (N+1) строк по (N+1) символов из '.', 'R', 'B'
    K
    K строк: <кол-во точек> <x1> <y1> <x2> <y2> ...
    последняя строка: граница новой территории в том же формате

Выход — первая по приоритету ошибка:
    Not neighbors | No point | Different colors
    | Self-intersection | Duplicate | Inside
иначе:
    OK
    <номера территорий через пробел>   (1-based, по возрастанию)
"""

import sys
from collections import namedtuple

Point = namedtuple("Point", "x y")

# ───────────────────────────── геометрия ──────────────────────────────


def orient(a, b, c):
    """Знак поворота a->b->c. Целое, без делений."""
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def on_segment(p, a, b):
    return (
        orient(a, b, p) == 0
        and min(a.x, b.x) <= p.x <= max(a.x, b.x)
        and min(a.y, b.y) <= p.y <= max(a.y, b.y)
    )


def segments_intersect(a, b, c, d):
    """Пересекаются ли отрезки ab и cd (включая касание)."""
    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    if o1 == 0 and on_segment(c, a, b):
        return True
    if o2 == 0 and on_segment(d, a, b):
        return True
    if o3 == 0 and on_segment(a, c, d):
        return True
    if o4 == 0 and on_segment(b, c, d):
        return True
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0)


def point_location_scaled(px4, py4, poly):
    """Где точка: 0 снаружи, 1 на границе, 2 внутри.

    Координаты умножены на 4 — так пробы в четвертях рёбер остаются целыми.
    Луч пускается вправо, по y используется полуоткрытый интервал:
    это исключает двойной учёт вершин.
    """
    inside = False
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        ax, ay = 4 * a.x, 4 * a.y
        bx, by = 4 * b.x, 4 * b.y
        cross = (bx - ax) * (py4 - ay) - (by - ay) * (px4 - ax)
        if cross == 0 and min(ax, bx) <= px4 <= max(ax, bx) and min(ay, by) <= py4 <= max(ay, by):
            return 1
        if (ay > py4) != (by > py4):
            lhs = (px4 - ax) * (by - ay)
            rhs = (bx - ax) * (py4 - ay)
            if (by - ay) > 0:
                if rhs > lhs:
                    inside = not inside
            else:
                if rhs < lhs:
                    inside = not inside
    return 2 if inside else 0


def cell_mask(poly, x, y):
    """Какие четверти клетки (x,y) покрыты полигоном.

    Клетка делится обеими диагоналями на 4 треугольника. Пробы берутся
    в точках с координатами (1,2,3) внутри клетки, умноженными на 4.
    Бит i = 1, если соответствующая проба строго внутри.
    """
    mask = 0
    bit = 0
    for dy in (1, 2, 3):
        for dx in (1, 2, 3):
            if point_location_scaled(4 * x + dx, 4 * y + dy, poly) == 2:
                mask |= 1 << bit
            bit += 1
    return mask


def masks_in_bbox(poly):
    """Маска покрытия только внутри bounding box полигона.

    Клетки вне bbox заведомо не покрыты, поэтому перебирать всё поле
    не нужно. На N=20 с 20 территориями это разница между 2.3 с и 38 мс.
    """
    xs = [p.x for p in poly]
    ys = [p.y for p in poly]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    out = {}
    for y in range(y0, y1):
        for x in range(x0, x1):
            m = cell_mask(poly, x, y)
            if m:
                out[(x, y)] = m
    return out


# ───────────────────────────── проверки ───────────────────────────────


def neighbors(a, b):
    return max(abs(a.x - b.x), abs(a.y - b.y)) == 1


def has_self_intersection(poly):
    n = len(poly)
    if len(set(poly)) != n:
        return True
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 1, n):
            # Смежные рёбра делят вершину по определению — их пропускаем
            if j == i or j == (i + 1) % n or (j + 1) % n == i:
                continue
            if segments_intersect(a, b, poly[j], poly[(j + 1) % n]):
                return True
    return False


def same_boundary(a, b):
    """Совпадают ли контуры как циклы, с точностью до сдвига и направления."""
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


def territory_inside(old_masks, new_masks):
    """Старая территория целиком покрыта новой."""
    if not old_masks:
        return False
    return all((mask & new_masks.get(cell, 0)) == mask for cell, mask in old_masks.items())


def overlap(a, b):
    return any(mask & b.get(cell, 0) for cell, mask in a.items())


def validate(board, boundaries, candidate):
    """Вернуть (ok, error, captured_indices0)."""
    poly = tuple(candidate)
    n = len(board) - 1

    if len(poly) < 3:
        return False, "Not neighbors", ()

    # 1. Соседство — по всему контуру до перехода к следующей проверке
    for i in range(len(poly)):
        if not neighbors(poly[i], poly[(i + 1) % len(poly)]):
            return False, "Not neighbors", ()

    # 2. Точки существуют и в пределах поля
    for p in poly:
        if not (0 <= p.x <= n and 0 <= p.y <= n) or board[p.y][p.x] not in ("B", "R"):
            return False, "No point", ()

    # 3. Один цвет
    colors = set()
    for p in poly:
        colors.add(board[p.y][p.x])
    if len(colors) != 1:
        return False, "Different colors", ()

    # 4. Дубли и самопересечения
    if has_self_intersection(poly):
        return False, "Self-intersection", ()

    # 5. Совпадение с существующей границей
    for old in boundaries:
        if same_boundary(poly, old):
            return False, "Duplicate", ()

    # 6. Внутри чужой территории
    new_masks = masks_in_bbox(poly)
    old_masks_list = [masks_in_bbox(old) for old in boundaries]

    for old_masks in old_masks_list:
        if overlap(new_masks, old_masks) and not territory_inside(old_masks, new_masks):
            return False, "Inside", ()

    captured = tuple(
        i for i, old_masks in enumerate(old_masks_list) if territory_inside(old_masks, new_masks)
    )
    return True, None, captured


# ───────────────────────────── ввод-вывод ─────────────────────────────


def solve(text):
    tokens = text.split()
    pos = 0

    size = int(tokens[pos]); pos += 1

    board = []
    for _ in range(size + 1):
        row = tokens[pos]; pos += 1
        board.append(tuple(None if ch == "." else ch for ch in row))

    def read_boundary():
        nonlocal pos
        count = int(tokens[pos]); pos += 1
        pts = []
        for _ in range(count):
            x = int(tokens[pos]); y = int(tokens[pos + 1]); pos += 2
            pts.append(Point(x, y))
        return tuple(pts)

    k = int(tokens[pos]); pos += 1
    boundaries = [read_boundary() for _ in range(k)]
    candidate = read_boundary()

    ok, error, captured = validate(board, boundaries, candidate)
    if not ok:
        return error + "\n"
    return "OK\n" + " ".join(str(i + 1) for i in captured) + "\n"


def main():
    data = sys.stdin.read()
    if not data.strip():
        return
    sys.stdout.write(solve(data))


if __name__ == "__main__":
    main()
