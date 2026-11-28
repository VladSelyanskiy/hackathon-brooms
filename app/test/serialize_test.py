"""Тесты сериализации: GameState переживает запись в JSON и обратно.

Запуск: .venv/bin/python -m pytest app/test/serialize_test.py -q
"""

from __future__ import annotations

import asyncio

import json

from app.serialize import state_from, state_to, turn_from, turn_to
from app.service import Service
from contracts.contracts import (
    CellCoverage,
    GameResult,
    GameSettings,
    Point,
    Score,
    Territory,
    Turn,
)


def fresh_state():
    svc = Service(now=lambda: 1_000_000, random_source=lambda: 0.0)
    from app.players import player_from_token
    a = player_from_token("a" * 64, "A")
    b = player_from_token("b" * 64, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6, gems_count=2, turn_limit_ms=300)))
    assert room.state is not None
    return room.state


def test_roundtrip_empty_state() -> None:
    state = fresh_state()
    restored = state_from(json.loads(json.dumps(state_to(state))))
    assert restored == state


def test_roundtrip_with_territory() -> None:
    state = fresh_state()
    territory = Territory(
        owner="B",
        boundary=(Point(0, 0), Point(1, 0), Point(1, 1), Point(0, 1)),
        area2=2,
        cells=(CellCoverage(x=0, y=0, halves=2),),
    )
    from dataclasses import replace
    state = replace(
        state,
        territories=(territory,),
        score2=Score(B=2, R=0),
        result=GameResult(reason="agreement", winner="B", score2=Score(B=2, R=0)),
    )
    restored = state_from(json.loads(json.dumps(state_to(state))))
    assert restored == state
    assert restored.territories[0].cells[0].halves == 2


def test_gems_survive_roundtrip() -> None:
    state = fresh_state()
    assert len(state.gems) == 2
    restored = state_from(json.loads(json.dumps(state_to(state))))
    assert restored.gems == state.gems


def test_turn_roundtrip() -> None:
    turn = Turn(place=Point(3, 4),
                wall=(Point(3, 4), Point(4, 4), Point(4, 5), Point(3, 5)))
    restored = turn_from(json.loads(json.dumps(turn_to(turn))))
    assert restored == turn


def test_turn_without_wall() -> None:
    turn = Turn(place=Point(1, 2))
    restored = turn_from(json.loads(json.dumps(turn_to(turn))))
    assert restored == turn
    assert restored.wall is None


def test_turn_wall_only() -> None:
    turn = Turn(wall=(Point(0, 0), Point(1, 0), Point(0, 1)))
    restored = turn_from(json.loads(json.dumps(turn_to(turn))))
    assert restored == turn
    assert restored.place is None
