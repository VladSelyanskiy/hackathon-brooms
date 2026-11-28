"""Восстановление партии после перезагрузки страницы.

Комната живёт в памяти сервера, но UI после F5 открывает лобби и теряет её.
resume() возвращает игрока в его партию по room_id + actor_id из browser storage.

Запуск: .venv/bin/python -m pytest app/test/resume_test.py -q
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.players import player_from_token
from app.service import Service
from app.store import Store
from contracts.contracts import GameSettings, Point, Turn


A = "a" * 64
B = "b" * 64


@pytest.fixture
def svc(tmp_path) -> Service:
    return Service(
        store=Store(tmp_path / "h.json"),
        now=lambda: 1_000_000,
        random_source=lambda: 0.0,
    )


def network_game(svc: Service):
    alice = player_from_token(A, "Alice")
    bob = player_from_token(B, "Bob")
    room = asyncio.run(svc.create_room(alice, GameSettings(size=6)))
    joined = asyncio.run(svc.join_room(room.id, bob))
    assert joined is not None and joined.state is not None
    return joined, alice, bob


# ─────────────────────────── resume ────────────────────────────────

def test_resume_returns_room_to_participant(svc: Service) -> None:
    room, alice, bob = network_game(svc)

    assert svc.resume(room.id, alice.id) is not None
    assert svc.resume(room.id, bob.id) is not None


def test_resume_rejects_stranger(svc: Service) -> None:
    """Зная room_id, посторонний не должен видеть партию."""
    room, alice, bob = network_game(svc)
    stranger = player_from_token("c" * 64, "Carol")

    assert svc.resume(room.id, stranger.id) is None


def test_resume_rejects_unknown_room(svc: Service) -> None:
    room, alice, bob = network_game(svc)
    assert svc.resume("нет-такой-комнаты", alice.id) is None


def test_resume_preserves_state_after_turns(svc: Service) -> None:
    """После ходов resume отдаёт актуальное состояние, а не стартовое."""
    room, alice, bob = network_game(svc)
    actor = room.colors[room.state.turn]
    assert actor is not None

    res = asyncio.run(svc.submit_turn(
        room.id, actor.id, room.state.revision, Turn(place=Point(2, 2))
    ))
    assert res.ok

    restored = svc.resume(room.id, alice.id)
    assert restored is not None
    assert restored.state is not None
    assert restored.state.revision == room.state.revision + 1
    assert restored.state.board[2][2] is not None


def test_resume_works_for_local_game(svc: Service) -> None:
    """В локальной игре id разведены суффиксом цвета — resume должен их знать."""
    same = player_from_token(A, "Один")
    room = asyncio.run(svc.start_local(same, same, GameSettings(size=6)))
    assert room.state is not None

    # В локальной игре цвета получили id с суффиксами
    color_b = room.colors["B"]
    assert color_b is not None
    assert svc.resume(room.id, color_b.id) is not None


# ─────────────────────────── my_rooms ──────────────────────────────

def test_my_rooms_lists_active_games(svc: Service) -> None:
    room, alice, bob = network_game(svc)

    mine = svc.my_rooms(alice.id)
    assert len(mine) == 1
    assert mine[0].id == room.id


def test_my_rooms_empty_for_stranger(svc: Service) -> None:
    room, alice, bob = network_game(svc)
    stranger = player_from_token("c" * 64, "Carol")
    assert svc.my_rooms(stranger.id) == []


def test_my_rooms_excludes_finished(svc: Service) -> None:
    """Завершённые партии в истории, а не в списке «вернуться»."""
    room, alice, bob = network_game(svc)
    actor = room.colors[room.state.turn]
    other = room.colors["R" if room.state.turn == "B" else "B"]
    assert actor is not None and other is not None

    offer = asyncio.run(svc.offer_end(room.id, actor.id, room.state.revision))
    assert offer.ok and offer.state is not None
    answer = asyncio.run(svc.answer_end(room.id, other.id,
                                        offer.state.revision, True))
    assert answer.ok

    assert svc.my_rooms(alice.id) == [], "завершённая партия не предлагается"


def test_my_rooms_excludes_waiting_lobby(svc: Service) -> None:
    """Комната без второго игрока — это лобби, а не «вернуться в партию»."""
    alice = player_from_token(A, "Alice")
    asyncio.run(svc.create_room(alice, GameSettings(size=6)))

    assert svc.my_rooms(alice.id) == [], "незапущенная комната не в списке"


def test_my_rooms_multiple_games(svc: Service) -> None:
    alice = player_from_token(A, "Alice")
    bob = player_from_token(B, "Bob")

    ids = []
    for _ in range(2):
        r = asyncio.run(svc.create_room(alice, GameSettings(size=6)))
        j = asyncio.run(svc.join_room(r.id, bob))
        assert j is not None
        ids.append(j.id)

    mine = svc.my_rooms(alice.id)
    assert len(mine) == 2
    assert {r.id for r in mine} == set(ids)


def test_my_rooms_sorted_by_revision(svc: Service) -> None:
    """Более активная партия — первой."""
    alice = player_from_token(A, "Alice")
    bob = player_from_token(B, "Bob")

    first = asyncio.run(svc.create_room(alice, GameSettings(size=6)))
    j1 = asyncio.run(svc.join_room(first.id, bob))
    assert j1 is not None and j1.state is not None

    second = asyncio.run(svc.create_room(alice, GameSettings(size=6)))
    j2 = asyncio.run(svc.join_room(second.id, bob))
    assert j2 is not None and j2.state is not None

    # В первой делаем ход — её revision выше
    actor = j1.colors[j1.state.turn]
    assert actor is not None
    asyncio.run(svc.submit_turn(first.id, actor.id, j1.state.revision,
                                Turn(place=Point(1, 1))))

    mine = svc.my_rooms(alice.id)
    assert mine[0].id == first.id, "активная партия первой"
