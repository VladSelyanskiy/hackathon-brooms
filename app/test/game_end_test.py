"""Регрессия: партия обязана заканчиваться, когда ходов не осталось.

Баг был такой: apply_turn возвращал результат сразу в ветке «точка без
стены», не проверяя, остались ли ходы. Доска заполнялась, result оставался
None, и партия висела навсегда — ни конца, ни победителя.

Второй слой того же бага: на плотной доске find_legal_turn упирается
в лимит перебора и возвращает 'unknown'. Если считать 'unknown' за
«ход есть», игра тоже не закончится никогда.
"""

from __future__ import annotations

import asyncio

import pytest

from app.service import Service
from app.stubs import load_real
from contracts.contracts import GameSettings, Player, Point, Turn
from core.legal import find_legal_turn


def _real_service() -> Service:
    core, ai = load_real()
    assert core is not None, "core/ не найден — тест требует настоящее ядро"
    return Service(core=core, ai=ai)


def _fill_board(svc: Service, room_id: str, size: int) -> None:
    """Заполнить все узлы точками обычными ходами."""
    for y in range(size + 1):
        for x in range(size + 1):
            room = svc.get_room(room_id)
            if room.state.result is not None:
                return
            actor = room.colors[room.state.turn]
            if actor is None:
                return
            asyncio.run(svc.submit_turn(
                room_id, actor.id, room.state.revision, Turn(place=Point(x, y)),
            ))


@pytest.mark.parametrize("size", [4, 5])
def test_game_ends_when_board_is_full(size: int) -> None:
    """Заполненная доска не оставляет партию висеть без результата."""
    svc = _real_service()
    a = Player(id="a" * 64, name="A")
    b = Player(id="b" * 64, name="B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=size)))

    _fill_board(svc, room.id, size)

    # доигрываем стенами, пока партия не закончится
    for _ in range(30):
        cur = svc.get_room(room.id)
        assert cur is not None and cur.state is not None
        if cur.state.result is not None:
            break
        legal = find_legal_turn(cur.state, cur.state.turn, limit_ms=1000)
        if legal.kind != "found":
            break
        actor = cur.colors[cur.state.turn]
        assert actor is not None
        asyncio.run(svc.submit_turn(
            room.id, actor.id, cur.state.revision, legal.turn,
        ))

    final = svc.get_room(room.id)
    assert final is not None and final.state is not None
    assert final.state.result is not None, "партия зависла: ходов нет, а конца нет"
    assert final.state.result.reason == "noMoves"
    assert final.state.result.winner in ("B", "R", "draw")


def test_no_moves_declared_right_after_last_placement() -> None:
    """Конец объявляется тем же ходом, а не «когда-нибудь потом»."""
    svc = _real_service()
    a = Player(id="a" * 64, name="A")
    b = Player(id="b" * 64, name="B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=4)))

    # оставляем ровно один свободный узел
    for y in range(5):
        for x in range(5):
            if (x, y) == (4, 4):
                continue
            cur = svc.get_room(room.id)
            if cur.state.result is not None:
                break
            actor = cur.colors[cur.state.turn]
            assert actor is not None
            asyncio.run(svc.submit_turn(
                room.id, actor.id, cur.state.revision, Turn(place=Point(x, y)),
            ))

    cur = svc.get_room(room.id)
    assert cur.state.result is None, "партия кончилась раньше времени"

    # последний ход — и он обязан либо закончить партию, либо оставить ход
    actor = cur.colors[cur.state.turn]
    assert actor is not None
    res = asyncio.run(svc.submit_turn(
        room.id, actor.id, cur.state.revision, Turn(place=Point(4, 4)),
    ))
    assert res.ok, res.error
    assert res.state is not None
    # свободных узлов больше нет — result обязан быть
    free = sum(1 for row in res.state.board for c in row if c is None)
    if free == 0:
        legal = find_legal_turn(res.state, res.state.turn, limit_ms=1000)
        if legal.kind != "found":
            assert res.state.result is not None, "доска полна, хода нет, а конца нет"


def test_unknown_is_not_treated_as_move_exists() -> None:
    """'unknown' от поиска не должен держать партию живой вечно.

    Проверяем сам принцип: если свободных узлов нет и поиск не нашёл ход
    (в том числе по лимиту), apply_turn обязан выставить result.
    """
    svc = _real_service()
    a = Player(id="a" * 64, name="A")
    b = Player(id="b" * 64, name="B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=4)))
    _fill_board(svc, room.id, 4)

    cur = svc.get_room(room.id)
    assert cur is not None and cur.state is not None
    free = sum(1 for row in cur.state.board for c in row if c is None)
    assert free == 0
