"""Сквозной тест части 3: два независимых клиента в одной комнате.

Проверяет то, чего не видно в юнит-тестах: что два разных игрока
с разными токенами действительно видят одно состояние и ходят по очереди.

Запуск: .venv/bin/python -m pytest app/test/two_clients_test.py -q
"""

from __future__ import annotations

import asyncio

import pytest

from app.players import player_from_token
from app.service import Service
from app.store import Store
from contracts.contracts import GameSettings, Point, Turn


@pytest.fixture
def svc(tmp_path) -> Service:
    return Service(
        store=Store(tmp_path / "h.json"),
        now=lambda: 1_000_000,
        random_source=lambda: 0.0,
    )


def test_two_clients_see_same_state(svc: Service) -> None:
    """Оба игрока читают одну комнату и видят одинаковый снимок."""
    alice = player_from_token("a" * 64, "Alice")
    bob = player_from_token("b" * 64, "Bob")

    room = asyncio.run(svc.create_room(alice, GameSettings(size=8)))
    assert svc.list_rooms()[0].host_name == "Alice"

    joined = asyncio.run(svc.join_room(room.id, bob))
    assert joined is not None and joined.state is not None

    # Оба «клиента» запрашивают комнату — получают один и тот же revision
    view_alice = svc.get_room(room.id)
    view_bob = svc.get_room(room.id)
    assert view_alice.state.revision == view_bob.state.revision
    assert view_alice.state.turn == view_bob.state.turn
    assert view_alice.state.board == view_bob.state.board


def test_clients_alternate_turns(svc: Service) -> None:
    """Ход одного виден другому, очередь переходит."""
    alice = player_from_token("a" * 64, "Alice")
    bob = player_from_token("b" * 64, "Bob")
    room = asyncio.run(svc.create_room(alice, GameSettings(size=8)))
    joined = asyncio.run(svc.join_room(room.id, bob))
    assert joined is not None and joined.state is not None

    # Кто ходит первым — решает random. Берём того, чей сейчас ход.
    first_color = joined.state.turn
    first_player = joined.colors[first_color]
    second_player = joined.colors["R" if first_color == "B" else "B"]
    assert first_player is not None and second_player is not None

    # Первый ход
    r1 = asyncio.run(svc.submit_turn(
        room.id, first_player.id, joined.state.revision, Turn(place=Point(1, 1))
    ))
    assert r1.ok, r1.error

    # Второй клиент видит обновление
    view = svc.get_room(room.id)
    assert view.state.revision == joined.state.revision + 1
    assert view.state.turn != first_color
    assert view.state.board[1][1] == first_color

    # Второй ход
    r2 = asyncio.run(svc.submit_turn(
        room.id, second_player.id, view.state.revision, Turn(place=Point(2, 2))
    ))
    assert r2.ok, r2.error
    assert r2.state.board[2][2] != first_color


def test_client_cannot_play_for_other(svc: Service) -> None:
    """Alice не может сходить за Bob, даже зная его цвет."""
    alice = player_from_token("a" * 64, "Alice")
    bob = player_from_token("b" * 64, "Bob")
    room = asyncio.run(svc.create_room(alice, GameSettings(size=8)))
    joined = asyncio.run(svc.join_room(room.id, bob))
    assert joined is not None and joined.state is not None

    # Ходит не тот, чей сейчас ход
    wrong_color = "R" if joined.state.turn == "B" else "B"
    wrong_player = joined.colors[wrong_color]
    assert wrong_player is not None

    res = asyncio.run(svc.submit_turn(
        room.id, wrong_player.id, joined.state.revision, Turn(place=Point(1, 1))
    ))
    assert not res.ok
    assert res.error == "wrongTurn"


def test_stale_view_rejected(svc: Service) -> None:
    """Клиент с устаревшим экраном не должен сделать второй ход."""
    alice = player_from_token("a" * 64, "Alice")
    bob = player_from_token("b" * 64, "Bob")
    room = asyncio.run(svc.create_room(alice, GameSettings(size=8)))
    joined = asyncio.run(svc.join_room(room.id, bob))
    assert joined is not None and joined.state is not None

    old_revision = joined.state.revision
    actor = joined.colors[joined.state.turn]
    assert actor is not None

    # Первый ход проходит
    r1 = asyncio.run(svc.submit_turn(
        room.id, actor.id, old_revision, Turn(place=Point(1, 1))
    ))
    assert r1.ok

    # Второй клик по тому же старому экрану — отклонён
    r2 = asyncio.run(svc.submit_turn(
        room.id, actor.id, old_revision, Turn(place=Point(2, 2))
    ))
    assert not r2.ok
    assert r2.error == "staleRevision"


def test_agreement_between_two_clients(svc: Service) -> None:
    """Часть 3.3: один предлагает, второй соглашается."""
    alice = player_from_token("a" * 64, "Alice")
    bob = player_from_token("b" * 64, "Bob")
    room = asyncio.run(svc.create_room(alice, GameSettings(size=8)))
    joined = asyncio.run(svc.join_room(room.id, bob))
    assert joined is not None and joined.state is not None

    color = joined.state.turn
    proposer = joined.colors[color]
    responder = joined.colors["R" if color == "B" else "B"]
    assert proposer is not None and responder is not None

    offer = asyncio.run(svc.offer_end(room.id, proposer.id, joined.state.revision))
    assert offer.ok and offer.state is not None
    assert offer.state.end_offer == color

    # Второй клиент видит предложение
    view = svc.get_room(room.id)
    assert view.state.end_offer == color

    answer = asyncio.run(svc.answer_end(
        room.id, responder.id, offer.state.revision, True
    ))
    assert answer.ok and answer.state is not None
    assert answer.state.result is not None
    assert answer.state.result.reason == "agreement"


def test_lobby_updates_after_join(svc: Service) -> None:
    """Часть 3.1: комната исчезает из списка ожидающих после подключения."""
    alice = player_from_token("a" * 64, "Alice")
    bob = player_from_token("b" * 64, "Bob")

    room = asyncio.run(svc.create_room(alice, GameSettings(size=8)))
    assert len(svc.list_rooms()) == 1

    asyncio.run(svc.join_room(room.id, bob))
    assert svc.list_rooms() == [], "занятая комната не должна висеть в лобби"


def test_second_room_independent(svc: Service) -> None:
    """Две комнаты не мешают друг другу."""
    alice = player_from_token("a" * 64, "Alice")
    bob = player_from_token("b" * 64, "Bob")
    carol = player_from_token("c" * 64, "Carol")
    dave = player_from_token("d" * 64, "Dave")

    r1 = asyncio.run(svc.create_room(alice, GameSettings(size=6)))
    r2 = asyncio.run(svc.create_room(carol, GameSettings(size=10)))
    assert len(svc.list_rooms()) == 2

    j1 = asyncio.run(svc.join_room(r1.id, bob))
    j2 = asyncio.run(svc.join_room(r2.id, dave))
    assert j1 is not None and j2 is not None
    assert j1.state.size == 6
    assert j2.state.size == 10

    # Ход в первой комнате не меняет вторую
    actor = j1.colors[j1.state.turn]
    assert actor is not None
    asyncio.run(svc.submit_turn(r1.id, actor.id, j1.state.revision,
                                Turn(place=Point(0, 0))))
    assert svc.get_room(r2.id).state.revision == j2.state.revision


def test_timer_expires_in_network_game(svc: Service) -> None:
    """Часть 5.1 в сетевой игре: время вышло — ход ушёл сопернику."""
    alice = player_from_token("a" * 64, "Alice")
    bob = player_from_token("b" * 64, "Bob")
    now = [1_000_000]
    svc.now = lambda: now[0]

    room = asyncio.run(svc.create_room(alice, GameSettings(size=6, turn_limit_ms=100)))
    joined = asyncio.run(svc.join_room(room.id, bob))
    assert joined is not None and joined.state is not None

    first_turn = joined.state.turn
    now[0] += 500
    changed = asyncio.run(svc.expire_if_needed(room.id, now[0]))
    assert changed is not None
    assert changed.turn != first_turn
