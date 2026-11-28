"""Проверка: hard проигрывает medium или дело в преимуществе первого хода.

Турнир показал medium(B) vs hard(R) = 4:2 в пользу medium. Прежде чем
объявлять стратегию hard слабой, надо исключить цвет: возможно, чёрные
(первый ход) просто выигрывают у всех.

Контрольные пары:
    hard vs hard    — если чёрные выигрывают заметно чаще, есть перевес цвета
    medium vs hard  — обратный цвет: hard чёрными против medium красными
"""

from __future__ import annotations

import asyncio
from collections import Counter

from app.service import Service
from app.stubs import load_real
from contracts.contracts import GameSettings


async def play(svc: Service, black: str, red: str, size: int = 6) -> str:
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


async def match(black: str, red: str, games: int = 6) -> Counter:
    core, ai = load_real()
    svc = Service(core=core, ai=ai)
    out: Counter = Counter()
    for _ in range(games):
        out[await play(svc, black, red)] += 1
    return out


async def main() -> None:
    print("контроль: одинаковая стратегия за оба цвета")
    for lvl in ("medium", "hard"):
        res = await match(lvl, lvl)
        print(f"  {lvl:6} vs {lvl:6}: {dict(res)}")

    print()
    print("hard чёрными против medium красными (обратный цвет):")
    res = await match("hard", "medium")
    print(f"  hard (B) vs medium (R): {dict(res)}")


if __name__ == "__main__":
    asyncio.run(main())
