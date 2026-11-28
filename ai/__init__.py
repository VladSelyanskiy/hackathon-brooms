"""Стратегии компьютера (часть 4).

Точка входа одна: `choose_turn(state, color, level, budget_ms)`.

Подхват нового уровня `hard` без правки кода: если в пакете появляется
модуль `hard` (или `grandmaster`, `grossmeister`) с функцией `choose_turn`,
он используется для уровня `hard` автоматически. Иначе работает
встроенная реализация из `strategies.py`.

Это позволяет ребятам положить свой «Гроссмейстер» в `ai/hard.py`
и не трогать ни `__init__.py`, ни сервис, ни UI.
"""

from __future__ import annotations

import importlib
from typing import Callable

from contracts.contracts import Color, GameState, Level, Turn

from .strategies import Strategy, generate_candidates

__all__ = ["Strategy", "choose_turn", "generate_candidates", "hard_implementation"]

# Имена модулей, которые считаются реализацией «Гроссмейстера».
# Проверяются по порядку, первый найденный побеждает.
_HARD_MODULES = ("hard", "grandmaster", "grossmeister", "grossmaster")


def _load_hard() -> Callable[..., Turn] | None:
    """Найти внешнюю реализацию hard, если она есть в пакете."""
    for name in _HARD_MODULES:
        try:
            module = importlib.import_module(f"{__name__}.{name}")
        except ImportError:
            continue
        fn = getattr(module, "choose_turn", None)
        if callable(fn):
            return fn
    return None


_HARD_FN = _load_hard()


def hard_implementation() -> str:
    """Чья реализация hard используется. Для отладки и логов."""
    return _HARD_FN.__module__ if _HARD_FN is not None else "ai.strategies"


def choose_turn(
    state: GameState,
    color: Color,
    level: Level = "medium",
    budget_ms: int = 1000,
) -> Turn:
    """Выбрать ход. Для уровня hard подхватывается внешняя реализация.

    Ядро подтягивается лениво: модуль не должен требовать core при импорте.
    """
    import core

    if level == "hard" and _HARD_FN is not None:
        return _HARD_FN(state, color, level, budget_ms)

    return Strategy(core).choose_turn(state, color, level, budget_ms)
