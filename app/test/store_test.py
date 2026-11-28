"""Тесты хранилища: атомарность, дубли, битый файл, рейтинг.

Запуск: .venv/bin/python -m pytest app/test/store_test.py -q
"""

from __future__ import annotations

import asyncio

import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.service import Service
from app.store import Store, StoreError
from contracts.contracts import (
    GameResult,
    GameSettings,
    Player,
    Score,
    Turn,
    Point,
)


def finished_room(svc: Service, winner: str = "alpha"):
    """Сетевая партия, доведённая до конца согласием.

    winner: "alpha" — победил игрок a*64, "beta" — b*64, "draw" — ничья.
    Цвета раздаются случайно, поэтому победителя привязываем к игроку,
    а не к цвету.
    """
    a = Player(id="a" * 64, name="Alpha")
    b = Player(id="b" * 64, name="Beta")
    room = asyncio.run(svc.create_room(a, GameSettings(size=6)))
    joined = asyncio.run(svc.join_room(room.id, b))
    assert joined is not None and joined.state is not None

    alpha_color = next(c for c, p in joined.colors.items() if p and p.id == a.id)
    if winner == "draw":
        winner_color: str = "draw"
    elif winner == "alpha":
        winner_color = alpha_color
    else:
        winner_color = "R" if alpha_color == "B" else "B"

    result = GameResult(reason="agreement", winner=winner_color, score2=Score(B=10, R=4))
    state = replace(joined.state, result=result, deadline_ms=None,
                    revision=joined.state.revision + 1)
    return replace(joined, state=state)


@pytest.fixture
def tmp_store(tmp_path: Path) -> Store:
    return Store(tmp_path / "history.json")


def test_missing_file_is_empty(tmp_path: Path) -> None:
    store = Store(tmp_path / "nope.json")
    assert store.list() == []
    assert store.ranking() == []


def test_save_and_list(tmp_store: Store) -> None:
    svc = Service(store=tmp_store)
    room = finished_room(svc)
    assert tmp_store.save_finished(room) is True

    entries = tmp_store.list()
    assert len(entries) == 1
    assert entries[0].game_id == room.id
    assert entries[0].result is not None
    assert entries[0].result.winner in ("B", "R")


def test_double_save_does_not_duplicate(tmp_store: Store) -> None:
    svc = Service(store=tmp_store)
    room = finished_room(svc)
    assert tmp_store.save_finished(room) is True
    assert tmp_store.save_finished(room) is False
    assert len(tmp_store.list()) == 1


def test_local_and_demo_not_saved(tmp_store: Store) -> None:
    """Часть 5.3: только сетевые партии двух людей."""
    svc = Service(store=tmp_store)
    a = Player(id="a" * 64, name="A")
    b = Player(id="b" * 64, name="B")

    local = asyncio.run(svc.start_local(a, b, GameSettings(size=6)))
    assert local.state is not None
    result = GameResult(reason="agreement", winner="B", score2=Score(B=2, R=0))
    local = replace(local, state=replace(local.state, result=result))
    assert tmp_store.save_finished(local) is False

    demo = asyncio.run(svc.start_demo("easy", "easy", GameSettings(size=6)))
    assert demo.state is not None
    demo = replace(demo, state=replace(demo.state, result=result))
    assert tmp_store.save_finished(demo) is False

    assert tmp_store.list() == []


def test_ranking_counts_points(tmp_store: Store) -> None:
    """Победа 3, ничья 1, поражение 0."""
    svc = Service(store=tmp_store)
    tmp_store.save_finished(finished_room(svc, winner="alpha"))

    rows = tmp_store.ranking()
    assert len(rows) == 2
    by_id = {r.player.id: r for r in rows}
    assert by_id["a" * 64].wins == 1
    assert by_id["a" * 64].points == 3
    assert by_id["b" * 64].losses == 1
    assert by_id["b" * 64].points == 0
    assert rows[0].player.id == "a" * 64, "победитель первым"


def test_ranking_draw(tmp_store: Store) -> None:
    svc = Service(store=tmp_store)
    tmp_store.save_finished(finished_room(svc, winner="draw"))
    rows = tmp_store.ranking()
    assert all(r.draws == 1 and r.points == 1 for r in rows)


def test_ranking_sorted_by_points_then_wins(tmp_store: Store) -> None:
    svc = Service(store=tmp_store)
    tmp_store.save_finished(finished_room(svc, winner="alpha"))
    tmp_store.save_finished(finished_room(svc, winner="alpha"))
    rows = tmp_store.ranking()
    assert rows[0].points == 6
    assert rows[1].points == 0


def test_persistence_across_reopen(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    svc = Service(store=Store(path))
    store = Store(path)
    store.save_finished(finished_room(svc))

    reopened = Store(path)
    assert len(reopened.list()) == 1
    assert len(reopened.ranking()) == 2


def test_corrupt_file_raises_not_overwrites(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text("{ это не json", encoding="utf-8")
    with pytest.raises(StoreError):
        Store(path)
    # Файл не должен быть перезаписан
    assert path.read_text(encoding="utf-8") == "{ это не json"


def test_unknown_version_raises(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"version": 99, "games": []}), encoding="utf-8")
    with pytest.raises(StoreError):
        Store(path)


def test_atomic_write_leaves_no_temp(tmp_path: Path) -> None:
    store = Store(tmp_path / "history.json")
    svc = Service(store=store)
    store.save_finished(finished_room(svc))
    leftovers = list(tmp_path.glob("*.tmp"))
    assert leftovers == [], f"остались временные файлы: {leftovers}"


def test_failed_write_keeps_previous_games(tmp_path: Path, monkeypatch) -> None:
    """Ошибка записи не должна терять ранее сохранённые партии."""
    path = tmp_path / "history.json"
    store = Store(path)
    svc = Service(store=store)
    store.save_finished(finished_room(svc))
    assert len(store.list()) == 1

    real_replace = __import__("os").replace
    def boom(src, dst):
        raise OSError("диск переполнен")
    monkeypatch.setattr("os.replace", boom)

    with pytest.raises(OSError):
        store.save_finished(finished_room(svc))

    monkeypatch.setattr("os.replace", real_replace)
    # Ранее сохранённая партия на диске цела
    assert len(Store(path).list()) == 1


def test_replay_returns_frames(tmp_store: Store) -> None:
    svc = Service(store=tmp_store)
    room = finished_room(svc)
    assert room.state is not None
    tmp_store.add_replay(room, [room.state, room.state])

    frames = tmp_store.replay(room.id)
    assert frames is not None
    assert len(frames) == 2


def test_replay_missing_returns_none(tmp_store: Store) -> None:
    assert tmp_store.replay("нет-такой-игры") is None


def test_history_records_mode(tmp_store: Store) -> None:
    """Режим партии сохраняется: нужно для отладки и фильтрации."""
    svc = Service(store=tmp_store)
    room = finished_room(svc)
    tmp_store.save_finished(room)

    entry = tmp_store.list()[0]
    assert entry.mode == "network"


def test_old_file_without_mode_still_reads(tmp_path: Path) -> None:
    """Файлы, записанные до появления поля, читаются как network."""
    path = tmp_path / "history.json"
    payload = {
        "version": 1,
        "games": [{
            "entry": {
                "gameId": "old-game",
                "players": {
                    "B": {"id": "a" * 64, "name": "Alpha"},
                    "R": {"id": "b" * 64, "name": "Beta"},
                },
                "startedAtMs": 100,
                "endedAtMs": 200,
                "result": {"reason": "agreement", "winner": "B",
                           "score2": {"B": 4, "R": 2}},
            },
            "frames": [],
        }],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")

    store = Store(path)
    entries = store.list()
    assert len(entries) == 1
    assert entries[0].mode == "network", "старый файл читается без падения"
