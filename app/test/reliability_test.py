"""Тесты надёжности: отложенная запись истории и очистка комнат.

Проверяют пункты «после 12:00» из ревью:
- fsync не должен блокировать event loop
- ошибка записи не теряет партию
- завершённые комнаты не копятся в памяти

Запуск: .venv/bin/python -m pytest app/test/reliability_test.py -q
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


def make_env(tmp_path: Path):
    store = Store(tmp_path / "h.json")
    now = [1_000_000]
    svc = Service(store=store, now=lambda: now[0], random_source=lambda: 0.0)
    return svc, store, now


def finish_quick(svc: Service, now: list[int]):
    """Создать сетевую партию и сразу завершить согласием."""
    a, b = player_from_token(A, "Alpha"), player_from_token(B, "Beta")
    room = asyncio.run(svc.create_room(a, GameSettings(size=6)))
    joined = asyncio.run(svc.join_room(room.id, b))
    assert joined is not None and joined.state is not None

    actor = joined.colors[joined.state.turn]
    other = joined.colors["R" if joined.state.turn == "B" else "B"]
    assert actor is not None and other is not None

    offer = asyncio.run(svc.offer_end(joined.id, actor.id, joined.state.revision))
    assert offer.ok and offer.state is not None
    answer = asyncio.run(svc.answer_end(joined.id, other.id,
                                        offer.state.revision, True))
    assert answer.ok
    return joined.id


# ── Отложенная запись ───────────────────────────────────────────────

def test_finish_queues_instead_of_writing(tmp_path: Path) -> None:
    """Финал не пишет на диск сразу — только ставит в очередь."""
    svc, store, now = make_env(tmp_path)
    finish_quick(svc, now)

    assert len(svc._pending_saves) == 1, "сохранение в очереди"
    assert store.list() == [], "на диск ещё не записано"


def test_flush_writes_to_disk(tmp_path: Path) -> None:
    svc, store, now = make_env(tmp_path)
    finish_quick(svc, now)

    written = asyncio.run(svc.flush_pending_saves())
    assert written == 1
    assert len(store.list()) == 1
    assert svc._pending_saves == [], "очередь очищена"


def test_flush_is_idempotent(tmp_path: Path) -> None:
    """Повторный flush не должен дублировать партию."""
    svc, store, now = make_env(tmp_path)
    finish_quick(svc, now)
    asyncio.run(svc.flush_pending_saves())
    asyncio.run(svc.flush_pending_saves())
    assert len(store.list()) == 1


def test_flush_on_empty_queue(tmp_path: Path) -> None:
    svc, store, now = make_env(tmp_path)
    assert asyncio.run(svc.flush_pending_saves()) == 0


def test_write_failure_keeps_game_in_queue(tmp_path: Path, monkeypatch) -> None:
    """Ошибка записи не теряет партию: она остаётся в очереди."""
    svc, store, now = make_env(tmp_path)
    finish_quick(svc, now)

    calls = {"n": 0}
    real = store.add_replay

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("диск переполнен")
        return real(*args, **kwargs)

    monkeypatch.setattr(store, "add_replay", flaky)

    written = asyncio.run(svc.flush_pending_saves())
    assert written == 0, "первая попытка упала"
    assert len(svc._pending_saves) == 1, "партия осталась в очереди"

    # Вторая попытка проходит
    written = asyncio.run(svc.flush_pending_saves())
    assert written == 1
    assert len(store.list()) == 1


def test_no_store_does_not_queue(tmp_path: Path) -> None:
    """Без хранилища очередь не растёт бесконечно."""
    svc = Service(store=None, now=lambda: 0, random_source=lambda: 0.0)
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    room = asyncio.run(svc.create_room(a, GameSettings(size=6)))
    joined = asyncio.run(svc.join_room(room.id, b))
    assert joined is not None and joined.state is not None

    actor = joined.colors[joined.state.turn]
    other = joined.colors["R" if joined.state.turn == "B" else "B"]
    assert actor is not None and other is not None
    offer = asyncio.run(svc.offer_end(joined.id, actor.id, joined.state.revision))
    assert offer.ok and offer.state is not None
    asyncio.run(svc.answer_end(joined.id, other.id, offer.state.revision, True))

    assert svc._pending_saves == [], "без store очередь не наполняется"


# ── Очистка комнат ──────────────────────────────────────────────────

def test_cleanup_keeps_active_rooms(tmp_path: Path) -> None:
    svc, store, now = make_env(tmp_path)
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    room = asyncio.run(svc.start_local(a, b, GameSettings(size=6)))

    now[0] += 10_000_000
    removed = svc.cleanup_finished()
    assert removed == 0
    assert svc.get_room(room.id) is not None, "активная комната не тронута"


def test_cleanup_keeps_recent_finished(tmp_path: Path) -> None:
    """Только что завершённая комната должна остаться: игрок смотрит результат."""
    svc, store, now = make_env(tmp_path)
    room_id = finish_quick(svc, now)

    removed = svc.cleanup_finished()
    assert removed == 0
    assert svc.get_room(room_id) is not None


def test_cleanup_removes_old_finished(tmp_path: Path) -> None:
    svc, store, now = make_env(tmp_path)
    room_id = finish_quick(svc, now)

    # Первый вызов только запоминает время финала
    svc.cleanup_finished()
    # Прошло больше keep_ms
    now[0] += 700_000
    removed = svc.cleanup_finished()
    assert removed == 1
    assert svc.get_room(room_id) is None


def test_cleanup_frees_all_dicts(tmp_path: Path) -> None:
    """Не должно оставаться записей в _locks, _started_at, _frames."""
    svc, store, now = make_env(tmp_path)
    room_id = finish_quick(svc, now)
    asyncio.run(svc.flush_pending_saves())

    svc.cleanup_finished()
    now[0] += 700_000
    svc.cleanup_finished()

    assert room_id not in svc.rooms
    assert room_id not in svc._locks
    assert room_id not in svc._started_at
    assert room_id not in svc._frames
    assert room_id not in svc._finished_at


def test_cleanup_preserves_history(tmp_path: Path) -> None:
    """История на диске переживает очистку памяти."""
    svc, store, now = make_env(tmp_path)
    room_id = finish_quick(svc, now)
    asyncio.run(svc.flush_pending_saves())

    svc.cleanup_finished()
    now[0] += 700_000
    svc.cleanup_finished()

    assert svc.get_room(room_id) is None
    assert len(store.list()) == 1, "история цела"
    assert store.replay(room_id) is not None, "повтор доступен"
