"""Проверка пунктов из docs/HANDOFF.md на текущем коде.

Каждый тест воспроизводит ровно тот сценарий, что описан в HANDOFF.
Если тест падает — пункт не исправлен.
"""

from __future__ import annotations

import asyncio
import time

import pytest

from app.service import Service
from app.stubs import load_real
from contracts.contracts import GameSettings, Point, Turn
from core.legal import find_legal_turn
from app.players import player_from_token


def real_service(now=None):
    core, ai = load_real()
    assert core is not None
    return Service(core=core, ai=ai, now=now)


# ─────────────── БЛОКЕР 1: конец после обычной точки ───────────────

def test_blocker1_game_ends_after_plain_placement():
    """N=4, свободна только (4,4). Последняя точка обязана дать result."""
    svc = real_service()
    a = player_from_token("a" * 64, "A")
    b = player_from_token("b" * 64, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=4)))

    for y in range(5):
        for x in range(5):
            if (x, y) == (4, 4):
                continue
            cur = svc.get_room(room.id)
            if cur.state.result is not None:
                break
            actor = cur.colors[cur.state.turn]
            asyncio.run(svc.submit_turn(
                room.id, actor.id, cur.state.revision, Turn(place=Point(x, y)),
            ))

    cur = svc.get_room(room.id)
    assert cur.state.result is None, "партия кончилась раньше последнего узла"

    actor = cur.colors[cur.state.turn]
    res = asyncio.run(svc.submit_turn(
        room.id, actor.id, cur.state.revision, Turn(place=Point(4, 4)),
    ))
    assert res.ok, res.error

    # доска заполнена, но стены ещё можно строить — это законные ходы.
    # Партия обязана закончиться, как только кончатся и они.
    for _ in range(10):
        cur = svc.get_room(room.id)
        if cur.state.result is not None:
            break
        legal = find_legal_turn(cur.state, cur.state.turn, limit_ms=1000)
        if legal.kind != "found":
            break
        actor = cur.colors[cur.state.turn]
        asyncio.run(svc.submit_turn(
            room.id, actor.id, cur.state.revision, legal.turn,
        ))

    final = svc.get_room(room.id)
    assert final.state.result is not None, (
        "БЛОКЕР 1: доска полна, ходов не осталось, а result=None"
    )


# ─────────────── БЛОКЕР 2: ИИ не объявляет ложный конец ───────────────

def test_blocker2_ai_does_not_declare_false_end():
    """ИИ не должен превращать 'unknown' в доказанный конец партии."""
    from ai import choose_turn
    from core import new_game

    # поле 8, все узлы B, территория B — почти всё поле
    state = new_game(8, "B", frozenset(), 0, None)
    board = [list(row) for row in state.board]
    for y in range(9):
        for x in range(9):
            board[y][x] = "B"
    from dataclasses import replace
    state = replace(state, board=tuple(tuple(r) for r in board),
                    turn="B", revision=1)

    # ход есть: стена (7,7)->(8,7)->(8,8)
    try:
        turn = choose_turn(state, "B", "hard", budget_ms=1000)
    except Exception as exc:  # noqa: BLE001
        if type(exc).__name__ == "NoMovesAvailable":
            pytest.fail("БЛОКЕР 2: ИИ объявил конец, хотя ход есть")
        raise
    assert turn is not None


# ─────────────── БЛОКЕР 3: демо не обрывается ───────────────

@pytest.mark.parametrize("level", ["easy", "medium", "hard"])
def test_blocker3_demo_reaches_end(level: str):
    """Демо на каждом уровне должно доходить до конца, а не падать на occupied."""
    svc = real_service()
    room = asyncio.run(svc.start_demo(level, level, GameSettings(size=5)))

    for _ in range(400):
        cur = svc.get_room(room.id)
        if cur.state.result is not None:
            return
        res = asyncio.run(svc.play_ai_turn(room.id, cur.state.turn))
        if not res.ok:
            assert res.error != "occupied", (
                f"БЛОКЕР 3: ИИ сходил в занятую точку на уровне {level}"
            )
            if res.error in ("gameOver", "wrongTurn"):
                return
            pytest.fail(f"демо оборвалось: {res.error}")

    pytest.fail("БЛОКЕР 3: демо не дошло до конца за 400 ходов")


# ─────────────── БЛОКЕР 4: досрочный финал в hotseat ───────────────

def test_blocker4_local_offer_can_be_answered():
    """В локальной игре соперник автора должен мочь принять предложение."""
    svc = real_service()
    a = player_from_token("a" * 64, "A")
    b = player_from_token("b" * 64, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6)))

    st = room.state
    author = room.colors[st.turn]
    other = room.colors["R" if st.turn == "B" else "B"]

    offer = asyncio.run(svc.offer_end(room.id, author.id, st.revision))
    assert offer.ok, offer.error

    # отвечает соперник — так и должен делать UI в hotseat
    answer = asyncio.run(svc.answer_end(
        room.id, other.id, offer.state.revision, True,
    ))
    assert answer.ok, f"БЛОКЕР 4: {answer.error}"
    assert answer.state.result is not None


# ─────────────── БАГ 6: ИИ не ходит после дедлайна ───────────────

def test_bug6_ai_cannot_move_after_deadline():
    """Снимок снят до дедлайна, ход применяется после — должен быть отклонён."""
    now = [0]
    svc = real_service(now=lambda: now[0])
    human = player_from_token("a" * 64, "Human")

    room = asyncio.run(svc.start_vs_ai(
        human, "B", "easy", GameSettings(size=6, turn_limit_ms=100),
    ))
    # человек ходит, ход переходит ИИ, дедлайн = 100
    st = room.state
    asyncio.run(svc.submit_turn(
        room.id, human.id, st.revision, Turn(place=Point(0, 0)),
    ))

    cur = svc.get_room(room.id)
    assert cur.state.deadline_ms == 100

    # время ушло за дедлайн, но тик ещё не сработал
    now[0] = 101
    res = asyncio.run(svc.play_ai_turn(room.id, cur.state.turn))
    if res.ok:
        pytest.fail("БАГ 6: ИИ сходил после дедлайна")


# ─────────────── ДЫРА 8: первый игрок в сети случайный ───────────────

@pytest.mark.parametrize("rnd,expected_host_first", [(0.1, True), (0.9, False)])
def test_hole8_first_player_is_random(rnd: float, expected_host_first: bool):
    """Часть 3.2: первый ход выбирается случайно, а не всегда host."""
    core, ai = load_real()
    svc = Service(core=core, ai=ai, random_source=lambda: rnd)
    host = player_from_token("a" * 64, "Host")
    guest = player_from_token("b" * 64, "Guest")

    room = asyncio.run(svc.create_room(host, GameSettings(size=6)))
    joined = asyncio.run(svc.join_room(room.id, guest))
    assert joined is not None

    first_player = joined.colors[joined.state.turn]
    host_first = first_player is not None and first_player.id == host.id
    assert host_first == expected_host_first, (
        f"ДЫРА 8: при random={rnd} первым всегда host"
    )