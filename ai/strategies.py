"""Стратегии компьютера. Часть 4 задания.

Бот умеет три вещи, без которых игра не имеет смысла:
  1. ставить точку (Place)
  2. ставить точку и сразу замыкать контур через неё (PlaceAndClose)
  3. замыкать контур по уже стоящим точкам (Close)

Кандидаты проверяются настоящим валидатором из `core` — бот не дублирует
правила и не может предложить нелегальный ход.

Уровни:
  easy   — случайный легальный ход
  medium — жадный: максимизирует немедленный прирост разницы счёта
  hard   — жадный + защита: учитывает, что останется сопернику
"""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Callable, Iterable

from contracts.contracts import (
    Color,
    GameState,
    Level,
    Point,
    Territory,
    Turn,
)

# ───────────────────────────── лимиты ──────────────────────────────
# Бот обязан укладываться в бюджет. Все поиски ограничены счётчиками,
# а не только временем: на демонстрации важна предсказуемость.

MAX_WALL_CANDIDATES = 40
"""Сколько контуров вообще рассматривать за ход."""

MAX_PATH_EXPANSIONS = 3000
"""Сколько вершин перебрать при поиске пути между соседями."""

MAX_PATHS_PER_PAIR = 4
"""Сколько разных путей пробовать между одной парой соседей."""

class NoMovesAvailable(RuntimeError):
    """Ходов нет вообще. Сервис должен завершить партию, а не считать это сбоем."""


NEIGHBOR_OFFSETS = tuple(
    (dx, dy)
    for dy in (-1, 0, 1)
    for dx in (-1, 0, 1)
    if (dx, dy) != (0, 0)
)


# ─────────────────────────── граф своих точек ──────────────────────

def _own_nodes(state: GameState, color: Color) -> list[Point]:
    n = state.size + 1
    return [
        Point(x, y)
        for y in range(n)
        for x in range(n)
        if state.board[y][x] == color
    ]


def _adjacency(state: GameState, color: Color) -> dict[Point, list[Point]]:
    """Соседство 8-связности между своими точками."""
    nodes = _own_nodes(state, color)
    own = set(nodes)
    adj: dict[Point, list[Point]] = {}
    for p in nodes:
        neighbours = []
        for dx, dy in NEIGHBOR_OFFSETS:
            q = Point(p.x + dx, p.y + dy)
            if q in own:
                neighbours.append(q)
        adj[p] = neighbours
    return adj


def _own_neighbours_of_empty(state: GameState, color: Color, p: Point) -> list[Point]:
    """Свои точки рядом с пустым узлом p."""
    n = state.size + 1
    out = []
    for dx, dy in NEIGHBOR_OFFSETS:
        q = Point(p.x + dx, p.y + dy)
        if 0 <= q.x < n and 0 <= q.y < n and state.board[q.y][q.x] == color:
            out.append(q)
    return out


# ───────────────────────── поиск контуров ──────────────────────────

def _paths_between(
    adj: dict[Point, list[Point]],
    start: Point,
    goal: Point,
    max_paths: int,
    budget: list[int],
) -> list[list[Point]]:
    """Простые пути от start до goal. Возвращает до max_paths штук.

    Разные пути между одними и теми же соседями дают разную площадь:
    короткий может дать треугольник на полклетки, длинный — целую клетку.
    Поэтому берём несколько, а не только кратчайший.
    """
    found: list[list[Point]] = []
    path: list[Point] = [start]
    used = {start}

    def dfs(cur: Point) -> None:
        if len(found) >= max_paths or budget[0] <= 0:
            return
        budget[0] -= 1
        for nxt in adj.get(cur, ()):
            if len(found) >= max_paths or budget[0] <= 0:
                return
            if nxt == goal:
                found.append(list(path))
                continue
            if nxt in used:
                continue
            used.add(nxt)
            path.append(nxt)
            dfs(nxt)
            path.pop()
            used.discard(nxt)

    dfs(start)
    return found


def _walls_through_point(
    state: GameState,
    color: Color,
    p: Point,
    validate: Callable[..., object],
    budget: list[int],
) -> list[tuple[Point, ...]]:
    """Все контуры, которые можно замкнуть, поставив точку в p.

    Контур = p -> A -> ...путь по своим точкам... -> B -> p.
    Соседей A и B ищем среди своих точек рядом с p.
    """
    neighbours = _own_neighbours_of_empty(state, color, p)
    if len(neighbours) < 2:
        return []

    adj = _adjacency(state, color)
    walls: list[tuple[Point, ...]] = []

    for i in range(len(neighbours)):
        for j in range(i + 1, len(neighbours)):
            a, b = neighbours[i], neighbours[j]
            for path in _paths_between(adj, a, b, MAX_PATHS_PER_PAIR, budget):
                if len(path) < 2:
                    continue
                contour = (p, *path)
                if len(contour) < 3:
                    continue
                # Валидатор из core — единственный источник истины о правилах
                verdict = validate(state.board, state.territories, contour)
                if getattr(verdict, "ok", False):
                    walls.append(contour)
                if budget[0] <= 0:
                    return walls
    return walls


def _existing_cycles(
    state: GameState,
    color: Color,
    validate: Callable[..., object],
    budget: list[int],
) -> list[tuple[Point, ...]]:
    """Контуры по уже стоящим своим точкам (Close без новой точки)."""
    adj = _adjacency(state, color)
    nodes = sorted(adj, key=lambda q: (q.y, q.x))
    walls: list[tuple[Point, ...]] = []

    for start in nodes:
        if budget[0] <= 0:
            break
        path = [start]
        used = {start}

        def dfs(cur: Point) -> bool:
            if budget[0] <= 0:
                return False
            budget[0] -= 1
            for nxt in adj.get(cur, ()):
                if nxt == start and len(path) >= 3:
                    contour = tuple(path)
                    verdict = validate(state.board, state.territories, contour)
                    if getattr(verdict, "ok", False):
                        walls.append(contour)
                        return True
                    continue
                # Канонический порядок: не заходим в точки меньше стартовой.
                # Так один и тот же цикл не находится n раз с разных начал.
                if nxt in used or (nxt.y, nxt.x) < (start.y, start.x):
                    continue
                used.add(nxt)
                path.append(nxt)
                if dfs(nxt):
                    return True
                path.pop()
                used.discard(nxt)
            return False

        dfs(start)
        if len(walls) >= MAX_WALL_CANDIDATES:
            break
    return walls


# ─────────────────────────── оценка хода ───────────────────────────

def _score_delta(before: GameState, after: GameState, color: Color) -> int:
    """Прирост разницы счёта в пользу color, в половинах клетки."""
    other: Color = "R" if color == "B" else "B"
    before_diff = before.score2.B - before.score2.R if color == "B" else before.score2.R - before.score2.B
    after_diff = after.score2.B - after.score2.R if color == "B" else after.score2.R - after.score2.B
    return after_diff - before_diff


def _evaluate(
    state: GameState,
    color: Color,
    turn: Turn,
    apply: Callable[..., object],
) -> tuple[int, int, int]:
    """Оценить ход: (прирост счёта, доп. ход, площадь захвата).

    Применяем ход настоящим движком — так оценка совпадает с тем,
    что увидит игрок. Никакого дублирования подсчёта очков.
    """
    result = apply(state, color, turn, 0)
    if not getattr(result, "ok", False) or result.state is None:
        return (-10**6, 0, 0)
    after = result.state
    delta = _score_delta(state, after, color)
    extra = 1 if after.turn == color else 0
    area = sum(t.area2 for t in after.territories) - sum(
        t.area2 for t in state.territories
    )
    return (delta, extra, area)


# ─────────────────────────── кандидаты ────────────────────────────

def generate_candidates(
    state: GameState,
    color: Color,
    validate: Callable[..., object],
    apply: Callable[..., object],
    *,
    want_walls: bool,
) -> list[tuple[Turn, tuple[int, int, int]]]:
    """Все легальные ходы с оценкой. Отсортировано по убыванию оценки."""
    n = state.size + 1
    empties = [
        Point(x, y)
        for y in range(n)
        for x in range(n)
        if state.board[y][x] is None
    ]

    candidates: list[tuple[Turn, tuple[int, int, int]]] = []
    budget = [MAX_PATH_EXPANSIONS]
    wall_count = 0

    if want_walls:
        # 1. Захваты через новую точку — главный источник очков
        for p in empties:
            if wall_count >= MAX_WALL_CANDIDATES or budget[0] <= 0:
                break
            for contour in _walls_through_point(state, color, p, validate, budget):
                turn = Turn(place=p, wall=contour)
                candidates.append((turn, _evaluate(state, color, turn, apply)))
                wall_count += 1
                if wall_count >= MAX_WALL_CANDIDATES:
                    break

        # 2. Захваты по уже стоящим точкам
        if wall_count < MAX_WALL_CANDIDATES and budget[0] > 0:
            for contour in _existing_cycles(state, color, validate, budget):
                turn = Turn(wall=contour)
                candidates.append((turn, _evaluate(state, color, turn, apply)))
                wall_count += 1
                if wall_count >= MAX_WALL_CANDIDATES:
                    break

    # 3. Обычные постановки — всегда есть, если есть свободный узел
    for p in empties:
        turn = Turn(place=p)
        candidates.append((turn, _evaluate(state, color, turn, apply)))

    candidates.sort(key=lambda pair: pair[1], reverse=True)
    return candidates


# ─────────────────────────── стратегии ────────────────────────────

class Strategy:
    """Три уровня. Один объект на процесс, без глобального состояния."""

    def __init__(self, core) -> None:
        self.core = core

    def choose_turn(
        self,
        state: GameState,
        color: Color,
        level: Level = "medium",
        budget_ms: int = 1000,
    ) -> Turn:
        """Выбрать ход. ГАРАНТИРОВАННО легальный.

        Резервная цепочка, если всё остальное не сработало:
          1. свободный узел -> поставить точку
          2. контур из core.find_legal_turn
          3. исключение (сервис превратит его в internalError)
        """
        validate = self.core.validate_boundary
        apply = self.core.apply_turn

        rng = random.Random(
            (state.revision << 7) ^ (state.turn_number << 3) ^ (1 if color == "B" else 2)
        )

        if level == "easy":
            # Случайный легальный ход, стены не ищем: уровень «почти случайный»
            empties = [
                Point(x, y)
                for y in range(state.size + 1)
                for x in range(state.size + 1)
                if state.board[y][x] is None
            ]
            if empties:
                return Turn(place=rng.choice(empties))
            return self._fallback_wall(state, color)

        want_walls = True
        candidates = generate_candidates(
            state, color, validate, apply, want_walls=want_walls
        )

        # Сортируем: сначала ходы с приростом, потом бесплатные контуры
        # (нулевой прирост, но легальный ход), потом всё остальное.
        # Выбрасывать контуры нельзя: на плотном поле это единственный ход.
        def rank(pair: tuple[Turn, tuple[int, int, int]]) -> tuple[int, int, int]:
            turn, (delta, extra, area) = pair
            useful = 1 if (delta > 0 or area > 0) else 0
            return (useful, delta, area)

        candidates.sort(key=rank, reverse=True)

        if not candidates:
            return self._fallback_wall(state, color)

        if level == "medium":
            # Жадный: лучший немедленный прирост. Немного случайности,
            # чтобы партии не повторялись.
            best = candidates[0][1]
            top = [t for t, score in candidates if score == best]
            return rng.choice(top) if top else candidates[0][0]

        # hard: жадный + защита. Из лучших ходов выбираем тот, после
        # которого сопернику остаётся меньше всего.
        top_n = candidates[:6]
        best_turn = top_n[0][0]
        best_key: tuple[int, int] | None = None

        for turn, (delta, extra, area) in top_n:
            result = apply(state, color, turn, 0)
            if not getattr(result, "ok", False) or result.state is None:
                continue
            after = result.state
            if after.result is not None:
                # Партия закончилась — это лучший исход, если мы победили
                winner_bonus = 1 if after.result.winner == color else 0
                key = (10**6 + winner_bonus, delta)
            else:
                other: Color = "R" if color == "B" else "B"
                threat = self._best_immediate_gain(after, other, validate, apply)
                # Свой прирост минус лучший ответ соперника
                key = (delta - threat, extra)
            if best_key is None or key > best_key:
                best_key = key
                best_turn = turn

        return best_turn

    def _best_immediate_gain(
        self,
        state: GameState,
        color: Color,
        validate: Callable[..., object],
        apply: Callable[..., object],
    ) -> int:
        """Лучший немедленный захват соперника. Для оценки угрозы."""
        candidates = generate_candidates(
            state, color, validate, apply, want_walls=True
        )
        if not candidates:
            return 0
        return max(0, candidates[0][1][0])

    def _fallback_wall(self, state: GameState, color: Color) -> Turn:
        """Резерв: контур, найденный ядром.

        Свой поиск ограничен MAX_PATH_EXPANSIONS и может не найти длинный
        контур на плотном поле. Ядро ищет полнее — поэтому спрашиваем его,
        причём с увеличенным лимитом: это последний шанс сделать ход.
        """
        legal = self.core.find_legal_turn(state, color)
        if legal.kind == "found" and legal.turn is not None:
            return legal.turn

        # Ядро не нашло за свой лимит — даём больше времени
        try:
            legal = self.core.find_legal_turn(state, color, limit_ms=2000)
        except TypeError:
            legal = self.core.find_legal_turn(state, color)
        if legal.kind == "found" and legal.turn is not None:
            return legal.turn

        # Ходов действительно нет — это конец партии, а не ошибка бота
        raise NoMovesAvailable("ходов нет: партия должна быть завершена")


def choose_turn(
    state: GameState,
    color: Color,
    level: Level = "medium",
    budget_ms: int = 1000,
) -> Turn:
    """Функция для `ai.choose_turn`, как в контракте.

    Ядро подтягивается лениво: модуль не должен требовать core при импорте.
    """
    import core

    return Strategy(core).choose_turn(state, color, level, budget_ms)
