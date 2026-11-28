"""Устойчивость к падениям core и ai.

core/ и ai/ пишут другие люди. Их баг не должен показывать игроку
трейсбек и ронять страницу — контракт обещает TurnResult с ошибкой.

Запуск: .venv/bin/python -m pytest app/test/resilience_test.py -q
"""

from __future__ import annotations

import asyncio

import pytest

from app.players import player_from_token
from app.service import Service
from contracts.contracts import (
    BoundaryResult,
    ExpiryResult,
    GameSettings,
    LegalTurn,
    Point,
    Turn,
    TurnResult,
)


A = "a" * 64
B = "b" * 64


class ExplodingCore:
    """Ядро, которое падает на каждом вызове."""

    def validate_boundary(self, *a, **k):
        raise RuntimeError("баг в геометрии")

    def new_game(self, *a, **k):
        raise RuntimeError("баг в new_game")

    def apply_turn(self, *a, **k):
        raise RuntimeError("баг в apply_turn")

    def find_legal_turn(self, *a, **k):
        raise RuntimeError("баг в find_legal_turn")

    def expire_turn(self, *a, **k):
        return ExpiryResult(state=a[0], expired=False)


class ExplodingAi:
    def choose_turn(self, *a, **k):
        raise RuntimeError("баг в ИИ")


def test_ai_exception_returns_error_not_traceback() -> None:
    """Падение ИИ не должно уходить в UI трейсбеком."""
    svc = Service(ai=ExplodingAi(), now=lambda: 0, random_source=lambda: 0.0)
    human = player_from_token(A, "Human")
    room = asyncio.run(svc.start_vs_ai(human, "B", "hard", GameSettings(size=6)))
    assert room.state is not None

    # Человек сходил — очередь у ИИ
    res = asyncio.run(svc.submit_turn(room.id, human.id, room.state.revision,
                                      Turn(place=Point(0, 0))))
    assert res.ok

    ai_res = asyncio.run(svc.play_ai_turn(room.id, "R"))
    assert not ai_res.ok
    assert ai_res.error == "internalError", "игрок видит понятную ошибку"


def test_core_exception_on_turn_returns_error() -> None:
    """Падение apply_turn не должно ронять обработчик хода."""
    svc = Service(now=lambda: 0, random_source=lambda: 0.0)
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6)))
    assert room.state is not None

    # Подменяем core на падающий уже после старта
    svc.core = ExplodingCore()
    actor = room.colors[room.state.turn]
    assert actor is not None

    res = asyncio.run(svc.submit_turn(room.id, actor.id, room.state.revision,
                                      Turn(place=Point(1, 1))))
    assert not res.ok
    assert res.error == "internalError"


def test_state_unchanged_after_core_exception() -> None:
    """После падения правил состояние не должно испортиться."""
    svc = Service(now=lambda: 0, random_source=lambda: 0.0)
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6)))
    assert room.state is not None
    before = room.state

    svc.core = ExplodingCore()
    actor = room.colors[before.turn]
    assert actor is not None
    asyncio.run(svc.submit_turn(room.id, actor.id, before.revision,
                                Turn(place=Point(1, 1))))

    after = svc.get_room(room.id).state
    assert after.revision == before.revision, "revision не сдвинулся"
    assert after.turn == before.turn, "очередь не передана"
    assert after.board == before.board, "доска не изменилась"


def test_find_legal_turn_exception_handled() -> None:
    """Падение поиска хода не должно ломать ход ИИ."""
    svc = Service(now=lambda: 0, random_source=lambda: 0.0)
    room = asyncio.run(svc.start_demo("easy", "easy", GameSettings(size=4)))
    assert room.state is not None

    svc.core = ExplodingCore()
    res = asyncio.run(svc.play_ai_turn(room.id, room.state.turn))
    assert not res.ok
    assert res.error == "internalError"


def test_working_core_still_works() -> None:
    """Обёртка не должна ломать нормальный путь."""
    svc = Service(now=lambda: 0, random_source=lambda: 0.0)
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6)))
    assert room.state is not None
    actor = room.colors[room.state.turn]
    assert actor is not None

    res = asyncio.run(svc.submit_turn(room.id, actor.id, room.state.revision,
                                      Turn(place=Point(1, 1))))
    assert res.ok, res.error
    assert res.state.board[1][1] is not None
