"""Сквозные сценарии: партия -> история -> повтор -> рейтинг.

Проверяет то, что не видно в юнит-тестах: что кадры действительно
накапливаются, что время партии записывается, что повтор открывается.

Запуск: .venv/bin/python -m pytest app/test/e2e_test.py -q
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.players import player_from_token
from app.service import Service
from app.store import Store
from contracts.contracts import GameSettings, Point, Turn


@pytest.fixture
def env(tmp_path: Path):
    store = Store(tmp_path / "history.json")
    now = [1_000_000]
    svc = Service(store=store, now=lambda: now[0], random_source=lambda: 0.0)
    return svc, store, now


def start_network(svc: Service):
    a = player_from_token("a" * 64, "Alpha")
    b = player_from_token("b" * 64, "Beta")
    room = asyncio.run(svc.create_room(a, GameSettings(size=6)))
    joined = asyncio.run(svc.join_room(room.id, b))
    assert joined is not None and joined.state is not None
    return joined


def play_turns(svc: Service, room_id: str, count: int, now: list[int]) -> None:
    for i in range(count):
        cur = svc.get_room(room_id)
        assert cur is not None and cur.state is not None
        actor = cur.colors[cur.state.turn]
        assert actor is not None
        now[0] += 1000
        res = asyncio.run(svc.submit_turn(
            room_id, actor.id, cur.state.revision, Turn(place=Point(i, i))
        ))
        assert res.ok, res.error


def finish_by_agreement(svc: Service, room_id: str) -> None:
    """Завершить согласием и записать историю.

    Запись теперь отложенная (вне блокировки комнаты), поэтому явно
    вызываем flush — в проде это делает серверный таймер.
    """
    cur = svc.get_room(room_id)
    assert cur is not None and cur.state is not None
    actor = cur.colors[cur.state.turn]
    other = cur.colors["R" if cur.state.turn == "B" else "B"]
    assert actor is not None and other is not None
    offer = asyncio.run(svc.offer_end(room_id, actor.id, cur.state.revision))
    assert offer.ok and offer.state is not None
    answer = asyncio.run(svc.answer_end(
        room_id, other.id, offer.state.revision, True
    ))
    assert answer.ok and answer.state is not None
    asyncio.run(svc.flush_pending_saves())


def test_full_game_reaches_history(env) -> None:
    svc, store, now = env
    room = start_network(svc)
    play_turns(svc, room.id, 4, now)
    finish_by_agreement(svc, room.id)

    entries = store.list()
    assert len(entries) == 1
    entry = entries[0]
    assert entry.game_id == room.id
    assert entry.result.reason == "agreement"
    assert {entry.players["B"].name, entry.players["R"].name} == {"Alpha", "Beta"}


def test_history_records_time(env) -> None:
    """Часть 5.3: «когда, кто с кем и с каким результатом»."""
    svc, store, now = env
    room = start_network(svc)
    play_turns(svc, room.id, 2, now)
    finish_by_agreement(svc, room.id)

    entry = store.list()[0]
    assert entry.started_at_ms == 1_000_000, "время старта записано"
    assert entry.ended_at_ms > entry.started_at_ms, "время конца позже старта"


def test_replay_has_all_frames(env) -> None:
    """Часть 5.5: повтор листается по кадрам."""
    svc, store, now = env
    room = start_network(svc)
    play_turns(svc, room.id, 3, now)
    finish_by_agreement(svc, room.id)

    frames = store.replay(room.id)
    assert frames is not None
    # старт + 3 хода + предложение + согласие = 6
    assert len(frames) >= 5, f"кадров мало: {len(frames)}"
    assert frames[0].revision == 0, "первый кадр — старт"
    assert frames[-1].result is not None, "последний кадр — финал"
    # revision строго растёт
    revisions = [f.revision for f in frames]
    assert revisions == sorted(revisions), "кадры в хронологическом порядке"
    assert len(set(revisions)) == len(revisions), "нет дублей кадров"


def test_ranking_after_game(env) -> None:
    svc, store, now = env
    room = start_network(svc)
    play_turns(svc, room.id, 2, now)
    finish_by_agreement(svc, room.id)

    rows = store.ranking()
    assert len(rows) == 2
    assert all(r.points >= 1 for r in rows), "ничья даёт по 1 очку"


def test_frames_not_leaked_after_finish(env) -> None:
    """После финала кадры уходят из памяти, но остаются на диске."""
    svc, store, now = env
    room = start_network(svc)
    play_turns(svc, room.id, 2, now)
    finish_by_agreement(svc, room.id)

    assert room.id not in svc._frames, "кадры выгружены из памяти"
    assert store.replay(room.id) is not None, "но доступны с диска"


def test_two_games_both_in_history(env) -> None:
    svc, store, now = env
    for _ in range(2):
        room = start_network(svc)
        play_turns(svc, room.id, 1, now)
        finish_by_agreement(svc, room.id)

    assert len(store.list()) == 2
    rows = store.ranking()
    assert len(rows) == 2, "те же два игрока, не четыре"
    assert all(r.draws == 2 for r in rows)


def test_timer_expiry_recorded_as_frame(env) -> None:
    """Пропуск по времени тоже должен попасть в повтор."""
    svc, store, now = env
    a = player_from_token("a" * 64, "Alpha")
    b = player_from_token("b" * 64, "Beta")
    room = asyncio.run(svc.create_room(a, GameSettings(size=6, turn_limit_ms=100)))
    joined = asyncio.run(svc.join_room(room.id, b))
    assert joined is not None

    now[0] += 500
    changed = asyncio.run(svc.expire_if_needed(room.id, now[0]))
    assert changed is not None
    frames = svc._frames.get(room.id, [])
    assert len(frames) == 2, "старт + пропуск по времени"
