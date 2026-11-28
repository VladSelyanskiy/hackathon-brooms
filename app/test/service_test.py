"""Тесты сервиса: комнаты, ходы, защита от рассинхрона, таймеры.

Запуск: .venv/bin/python -m pytest app/test/service_test.py -q
"""

from __future__ import annotations

import asyncio

import pytest

from app.service import Service
from contracts.contracts import GameSettings, Point, Turn

HOST = "a" * 64
GUEST = "b" * 64
THIRD = "c" * 64


@pytest.fixture
def svc() -> Service:
    return Service(now=lambda: 1_000_000, random_source=lambda: 0.0)


def pid(token: str) -> str:
    import hashlib
    return hashlib.sha256(token.encode()).hexdigest()


def player(token: str, name: str):
    from app.players import player_from_token
    return player_from_token(token, name)


# ───────────────────────────── часть 2 ─────────────────────────────

def test_local_game_starts_immediately(svc: Service) -> None:
    a, b = player(HOST, "Arseniy"), player(GUEST, "Grisha")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=10, gems_count=3)))

    assert room.state is not None
    assert room.mode == "local"
    assert len(room.gems) == 3
    assert all(0 <= g.x < 10 and 0 <= g.y < 10 for g in room.gems)
    assert svc.list_rooms() == []


def test_local_game_not_in_lobby(svc: Service) -> None:
    a, b = player(HOST, "A"), player(GUEST, "B")
    asyncio.run(svc.start_local(a, b, GameSettings(size=6)))
    assert svc.list_rooms() == []


# ───────────────────────────── часть 3 ─────────────────────────────

def test_network_room_waits_then_starts(svc: Service) -> None:
    a, b = player(HOST, "A"), player(GUEST, "B")
    room = asyncio.run(svc.create_room(a, GameSettings(size=10)))

    assert room.state is None
    assert len(svc.list_rooms()) == 1

    joined = asyncio.run(svc.join_room(room.id, b))
    assert joined is not None
    assert joined.state is not None
    assert svc.list_rooms() == []
    assert set(joined.colors) == {"B", "R"}


def test_third_player_rejected(svc: Service) -> None:
    a, b, c = player(HOST, "A"), player(GUEST, "B"), player(THIRD, "C")
    room = asyncio.run(svc.create_room(a, GameSettings(size=8)))
    assert asyncio.run(svc.join_room(room.id, b)) is not None
    assert asyncio.run(svc.join_room(room.id, c)) is None


def test_host_cannot_join_own_room(svc: Service) -> None:
    a = player(HOST, "A")
    room = asyncio.run(svc.create_room(a, GameSettings(size=8)))
    assert asyncio.run(svc.join_room(room.id, a)) is None


def test_first_player_is_random(svc: Service) -> None:
    """Часть 3.2: первый ход выбирается случайно."""
    a, b = player(HOST, "A"), player(GUEST, "B")
    seen: set[str] = set()
    for seed in (0.1, 0.9):
        s = Service(now=lambda: 0, random_source=lambda v=seed: v)
        room = asyncio.run(s.create_room(a, GameSettings(size=6)))
        joined = asyncio.run(s.join_room(room.id, b))
        assert joined is not None and joined.state is not None
        seen.add(joined.state.turn)
    assert seen == {"B", "R"}, "оба цвета должны встречаться как первый"


# ─────────────────────────── ходы и защита ──────────────────────────

def _started(svc: Service):
    a, b = player(HOST, "A"), player(GUEST, "B")
    room = asyncio.run(svc.create_room(a, GameSettings(size=10)))
    joined = asyncio.run(svc.join_room(room.id, b))
    assert joined is not None and joined.state is not None
    return joined


def test_turn_accepted_and_queue_passed(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    assert actor is not None

    res = asyncio.run(svc.submit_turn(room.id, actor.id, st.revision,
                                      Turn(place=Point(3, 4))))
    assert res.ok, res.error
    assert res.state is not None
    assert res.state.board[4][3] == st.turn
    assert res.state.turn != st.turn
    assert res.state.revision == st.revision + 1


def test_wrong_actor_rejected(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    res = asyncio.run(svc.submit_turn(room.id, "z" * 64, st.revision,
                                      Turn(place=Point(1, 1))))
    assert not res.ok and res.error == "wrongActor"


def test_stale_revision_rejected(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    assert actor is not None
    res = asyncio.run(svc.submit_turn(room.id, actor.id, st.revision - 1,
                                      Turn(place=Point(1, 1))))
    assert not res.ok and res.error == "staleRevision"


def test_wrong_turn_rejected(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    other = room.colors["R" if st.turn == "B" else "B"]
    assert other is not None
    res = asyncio.run(svc.submit_turn(room.id, other.id, st.revision,
                                      Turn(place=Point(1, 1))))
    assert not res.ok and res.error == "wrongTurn"


def test_occupied_node_rejected(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    assert actor is not None
    first = asyncio.run(svc.submit_turn(room.id, actor.id, st.revision,
                                        Turn(place=Point(2, 2))))
    assert first.ok and first.state is not None

    other = room.colors[first.state.turn]
    assert other is not None
    second = asyncio.run(svc.submit_turn(room.id, other.id, first.state.revision,
                                         Turn(place=Point(2, 2))))
    assert not second.ok and second.error == "occupied"


def test_empty_turn_rejected(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    assert actor is not None
    res = asyncio.run(svc.submit_turn(room.id, actor.id, st.revision, Turn()))
    assert not res.ok and res.error == "invalidWall"


def test_out_of_bounds_rejected(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    assert actor is not None
    res = asyncio.run(svc.submit_turn(room.id, actor.id, st.revision,
                                      Turn(place=Point(-1, 0))))
    assert not res.ok and res.error == "outOfBounds"


# ─────────────────────────── таймер (5.1) ───────────────────────────

def test_timer_stored_and_expires() -> None:
    now = [1_000_000]
    svc = Service(now=lambda: now[0], random_source=lambda: 0.0)
    a, b = player(HOST, "A"), player(GUEST, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6, turn_limit_ms=500)))

    assert room.state is not None
    assert room.state.turn_limit_ms == 500
    assert room.state.deadline_ms == 1_000_500

    # до дедлайна ничего не происходит
    assert asyncio.run(svc.expire_if_needed(room.id, 1_000_400)) is None

    # после дедлайна ход переходит
    now[0] = 1_000_600
    changed = asyncio.run(svc.expire_if_needed(room.id, 1_000_600))
    assert changed is not None
    assert changed.turn != room.state.turn
    assert changed.deadline_ms == 1_001_100


def test_expire_happens_once() -> None:
    now = [1_000_000]
    svc = Service(now=lambda: now[0], random_source=lambda: 0.0)
    a, b = player(HOST, "A"), player(GUEST, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6, turn_limit_ms=100)))

    now[0] = 1_000_200
    first = asyncio.run(svc.expire_if_needed(room.id, now[0]))
    assert first is not None
    second = asyncio.run(svc.expire_if_needed(room.id, now[0]))
    assert second is None, "повторный tick не должен передавать ход ещё раз"


def test_expired_turn_checked_before_move() -> None:
    """Просроченный клик не должен проходить как обычный ход."""
    now = [1_000_000]
    svc = Service(now=lambda: now[0], random_source=lambda: 0.0)
    a, b = player(HOST, "A"), player(GUEST, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6, turn_limit_ms=100)))
    assert room.state is not None

    now[0] = 1_000_500  # время истекло
    actor = room.colors[room.state.turn]
    assert actor is not None
    res = asyncio.run(svc.submit_turn(room.id, actor.id, room.state.revision,
                                      Turn(place=Point(1, 1))))
    # Ход отклонён. staleRevision, а не wrongTurn: снимок клиента устарел,
    # потому что сервер уже передал ход по таймауту. Для UI это разные
    # сообщения — «обнови экран» против «сейчас не твой ход».
    assert not res.ok
    assert res.error == "staleRevision"


# ───────────────────── досрочное завершение (3.3) ────────────────────

def test_offer_and_accept_ends_game(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    other = room.colors["R" if st.turn == "B" else "B"]
    assert actor is not None and other is not None

    offer = asyncio.run(svc.offer_end(room.id, actor.id, st.revision))
    assert offer.ok and offer.state is not None
    assert offer.state.end_offer == st.turn

    answer = asyncio.run(svc.answer_end(room.id, other.id,
                                        offer.state.revision, True))
    assert answer.ok and answer.state is not None
    assert answer.state.result is not None
    assert answer.state.result.reason == "agreement"
    assert answer.state.deadline_ms is None


def test_second_offer_rejected(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    assert actor is not None
    first = asyncio.run(svc.offer_end(room.id, actor.id, st.revision))
    assert first.ok and first.state is not None
    second = asyncio.run(svc.offer_end(room.id, actor.id, first.state.revision))
    assert not second.ok and second.error == "pendingOffer"


def test_author_cannot_answer_own_offer(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    assert actor is not None
    offer = asyncio.run(svc.offer_end(room.id, actor.id, st.revision))
    assert offer.ok and offer.state is not None
    answer = asyncio.run(svc.answer_end(room.id, actor.id,
                                        offer.state.revision, True))
    assert not answer.ok and answer.error == "invalidOffer"


def test_decline_clears_offer(svc: Service) -> None:
    room = _started(svc)
    st = room.state
    actor = room.colors[st.turn]
    other = room.colors["R" if st.turn == "B" else "B"]
    assert actor is not None and other is not None
    offer = asyncio.run(svc.offer_end(room.id, actor.id, st.revision))
    assert offer.ok and offer.state is not None
    answer = asyncio.run(svc.answer_end(room.id, other.id,
                                        offer.state.revision, False))
    assert answer.ok and answer.state is not None
    assert answer.state.end_offer is None
    assert answer.state.result is None


# ───────────────────── часть 4: против компьютера ────────────────────

def test_vs_ai_setup_and_turn(svc: Service) -> None:
    human = player(HOST, "Human")
    room = asyncio.run(svc.start_vs_ai(human, "B", "hard", GameSettings(size=8)))

    assert room.ai_levels["R"] == "hard"
    assert room.ai_levels["B"] is None
    assert room.colors["B"] is not None
    assert room.colors["R"] is None
    assert room.state is not None
    assert room.state.turn == "B", "человек ходит первым"

    # ИИ не играет за человека
    res = asyncio.run(svc.play_ai_turn(room.id, "B"))
    assert not res.ok and res.error == "wrongTurn"

    # Человек сходил — теперь очередь ИИ
    human_turn = asyncio.run(svc.submit_turn(room.id, human.id,
                                             room.state.revision,
                                             Turn(place=Point(0, 0))))
    assert human_turn.ok and human_turn.state is not None
    ai_turn = asyncio.run(svc.play_ai_turn(room.id, "R"))
    assert ai_turn.ok, ai_turn.error


def test_ai_level_switchable_midgame(svc: Service) -> None:
    human = player(HOST, "Human")
    room = asyncio.run(svc.start_vs_ai(human, "B", "hard", GameSettings(size=8)))
    asyncio.run(svc.set_ai_level(room.id, "R", "easy"))
    assert svc.get_room(room.id).ai_levels["R"] == "easy"
    asyncio.run(svc.set_ai_level(room.id, "R", None))
    assert svc.get_room(room.id).ai_levels["R"] is None


# ─────────────────────── часть 5.6: деморежим ────────────────────────

def test_demo_both_sides_ai(svc: Service) -> None:
    room = asyncio.run(svc.start_demo("easy", "hard", GameSettings(size=6)))
    assert room.ai_levels == {"B": "easy", "R": "hard"}
    assert room.colors == {"B": None, "R": None}
    assert room.state is not None

    res = asyncio.run(svc.play_ai_turn(room.id, room.state.turn))
    assert res.ok, res.error


def test_demo_plays_several_turns(svc: Service) -> None:
    room = asyncio.run(svc.start_demo("easy", "easy", GameSettings(size=4)))
    for _ in range(5):
        current = svc.get_room(room.id)
        assert current is not None and current.state is not None
        if current.state.result is not None:
            break
        res = asyncio.run(svc.play_ai_turn(room.id, current.state.turn))
        assert res.ok, res.error
