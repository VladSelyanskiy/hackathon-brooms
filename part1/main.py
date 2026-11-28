"""Часть 1: консольное решение для Codeforces.

Читает задачу со stdin, печатает ответ в stdout. Никаких файлов,
никаких аргументов командной строки — Codeforces подаёт вход на stdin.

Формат входа:
    N
    (N+1) строк по (N+1) символов из '.', 'R', 'B'
    K
    K строк: <кол-во точек> <x1> <y1> <x2> <y2> ...
    последняя строка: граница новой территории в том же формате

Формат выхода:
    Not neighbors | No point | Different colors | Self-intersection
    | Duplicate | Inside
    либо
    OK
    <номера территорий через пробел>   (1-based, по возрастанию)
"""

from __future__ import annotations

import os
import sys

# Запуск как `python3 part1/main.py` не добавляет корень репозитория в sys.path,
# а на Codeforces файл лежит рядом с остальными. Добавляем корень явно.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from contracts.contracts import Point, Territory, format_cf  # noqa: E402
from core import validate_boundary  # noqa: E402

Boundary = tuple[Point, ...]


def parse_input(text: str) -> tuple[tuple[tuple[str | None, ...], ...], tuple[Boundary, ...], Boundary]:
    """Разобрать вход.

    Читаем токены через split() — он режет по любым пробельным символам,
    включая переводы строк. В официальном примере пары координат стоят
    на отдельных строках, так что построчное чтение сломалось бы.
    """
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
    """Решить задачу. Возвращает ровно те байты, что ждёт Codeforces."""
    board, boundaries, candidate = parse_input(text)

    # Территории нужны валидатору только границами: площадь и клетки
    # он не использует, а считать их на каждый тест — лишняя работа.
    territories = tuple(
        Territory(owner="B", boundary=b, area2=0, cells=()) for b in boundaries
    )

    result = validate_boundary(board, territories, candidate)
    return format_cf(result)


def main() -> None:
    data = sys.stdin.read()
    if not data.strip():
        return
    sys.stdout.write(solve(data))


if __name__ == "__main__":
    main()
