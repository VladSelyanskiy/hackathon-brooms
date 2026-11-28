"""Стратегии компьютера (часть 4).

Точка входа одна: `choose_turn(state, color, level, budget_ms)`.

Реализация в `strategy.py` — три уровня: easy, medium, hard
(hard = минимакс с альфа-бета отсечением на 3 действия вперёд).

Если в пакете появится отдельный модуль `hard` (или `grandmaster`),
он подхватится автоматически и заменит уровень hard.
"""

from __future__ import annotations

import importlib
from typing import Callable

from contracts.contracts import Color, GameState, Level, Turn

from .strategy import choose_turn as _base_choose_turn

__all__ = ["choose_turn", "hard_implementation"]

# Имена модулей, которые считаются отдельной реализацией «Гроссмейстера».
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
            return fn  # type: ignore[return-value]
    return None


_HARD_FN = _load_hard()


def hard_implementation() -> str:
    """Чья реализация hard используется. Для отладки и логов."""
    return _HARD_FN.__module__ if _HARD_FN is not None else "ai.strategy"


def choose_turn(
    state: GameState,
    color: Color,
    level: Level = "medium",
    budget_ms: int = 1000,
) -> Turn:
    """Выбрать ход. Для hard подхватывается внешняя реализация, если она есть."""
    if level == "hard" and _HARD_FN is not None:
        return _HARD_FN(state, color, level, budget_ms)
    return _base_choose_turn(state, color, level, budget_ms)
