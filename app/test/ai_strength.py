"""ПУНКТ 11 из HANDOFF: проверить, что hard реально сильнее.

Не багфикс, а измерение. Без этого «три уровня сложности» — формальность:
если hard не обыгрывает medium, стратегии нет, как бы красиво она ни
выглядела в коде.

Запуск (медленно, ~1-2 минуты):
    python -m app.test.ai_strength
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter

from app.service import Service
from app.stubs import load_real
from contracts.contracts import GameSettings


async def play_game(svc: Service, black: str, red: str, size: int = 6) -> str:
    """Одна партия ИИ против ИИ. Возвращает победителя: 'B', 'R' или 'draw'."""
    room = await svc.start_demo(black, red, GameSettings(size=size))
    for _ in range(600):
        cur = svc.get_room(room.id)
        if cur.state.result is not None:
            return cur.state.result.winner
        res = await svc.play_ai_turn(room.id, cur.state.turn)
        if not res.ok and res.error in ("gameOver", "wrongTurn"):
            cur = svc.get_room(room.id)
            return cur.state.result.winner if cur.state.result else "unknown"
    return "timeout"


async def match(black: str, red: str, games: int = 6, size: int = 6) -> Counter:
    core, ai = load_real()
    svc = Service(core=core, ai=ai)
    result: Counter = Counter()
    for _ in range(games):
        result[await play_game(svc, black, red, size)] += 1
    return result


def measure_turn_time(level: str, size: int = 20) -> float:
    """Сколько думает ИИ на большом поле. Бюджет — 1000 мс."""
    from ai import choose_turn
    from core import new_game

    state = new_game(size, "B", frozenset(), 0, None)
    started = time.monotonic()
    choose_turn(state, "B", level, budget_ms=1000)
    return time.monotonic() - started


async def main() -> None:
    pairs = [("easy", "medium"), ("medium", "hard"), ("easy", "hard")]
    for black, red in pairs:
        res = await match(black, red)
        print(f"{black:7} (B) vs {red:7} (R): {dict(res)}")

    print()
    for level in ("easy", "medium", "hard"):
        took = measure_turn_time(level)
        flag = " ПРЕВЫШЕН" if took > 1.0 else ""
        print(f"{level:7} на поле 20x20: {took:.2f}с{flag}")


if __name__ == "__main__":
    asyncio.run(main())
